import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel as PydanticBaseModel
from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from app.database import (
    db_operation_context,
    get_db,
    SessionLocal,
    set_session_context,
)
from app.models import GrammarFeature, Lemma, ReviewLog, Root, Sentence, SentenceReviewLog, SentenceWord, UserLemmaKnowledge
from app.schemas import (
    BulkSyncIn,
    ConfusionAnalysisOut,
    ReintroResultIn,
    SentenceSessionOut,
    SentenceReviewSubmitIn,
    SentenceReviewSubmitOut,
    SessionEndOut,
    TodayProgressOut,
    SprintProgressOut,
    SessionSummaryOut,
    VerseReviewIn,
    WordJourneyItem,
    WrapUpIn,
    WrapUpOut,
    WrapUpCardOut,
    RecapIn,
)
from app.services.listening import get_listening_candidates
from app.services.interaction_logger import log_interaction
from app.services.known_words import count_known_words
from app.services.sentence_selector import build_session
from app.services.sentence_review_service import submit_sentence_review, undo_sentence_review
from app.services.sentence_eligibility import (
    MAPPING_VERIFICATION_HARDENED_AT,
    reviewable_sentence_clauses,
)
from app.services.lemma_vocalization import lexical_diacritic_count
from app.services.sentence_validator import (
    _is_function_word,
    is_function_word_lemma,
    FUNCTION_WORDS,
    FUNCTION_WORD_GLOSSES,
    strip_diacritics,
)
from app.services.transliteration import transliterate_arabic, transliterate_lemma

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/review", tags=["review"])


def _review_card_key(log_id: int, client_review_id: str | None) -> str:
    """Collapse one passage card's child-sentence log IDs into one card key."""
    if not client_review_id:
        return f"legacy:{log_id}"
    base, marker, suffix = client_review_id.rpartition(":s")
    return base if marker and suffix.isdigit() else client_review_id


def _session_activity_counts(db: Session, session_id: str) -> dict[str, int]:
    """Return card-, text-, and word-level activity for an honest session summary."""
    sentence_rows = (
        db.query(
            SentenceReviewLog.id,
            SentenceReviewLog.client_review_id,
            Sentence.source,
        )
        .join(Sentence, Sentence.id == SentenceReviewLog.sentence_id)
        .filter(SentenceReviewLog.session_id == session_id)
        .all()
    )
    card_keys: set[str] = set()
    passage_keys: set[str] = set()
    for log_id, client_review_id, source in sentence_rows:
        key = _review_card_key(log_id, client_review_id)
        card_keys.add(key)
        if source == "passage":
            passage_keys.add(key)

    arabic_word_count = (
        db.query(func.count(SentenceWord.id))
        .select_from(SentenceReviewLog)
        .join(SentenceWord, SentenceWord.sentence_id == SentenceReviewLog.sentence_id)
        .filter(SentenceReviewLog.session_id == session_id)
        .scalar()
        or 0
    )
    word_row = (
        db.query(
            func.count(ReviewLog.id).label("total"),
            func.sum(case((ReviewLog.rating == 1, 1), else_=0)).label("red"),
            func.sum(case((ReviewLog.rating == 2, 1), else_=0)).label("yellow"),
            func.sum(case((ReviewLog.rating >= 3, 1), else_=0)).label("green"),
        )
        .filter(
            ReviewLog.session_id == session_id,
            ReviewLog.sentence_id.isnot(None),
        )
        .first()
    )
    return {
        "review_card_count": len(card_keys),
        "passage_card_count": len(passage_keys),
        "arabic_word_count": int(arabic_word_count),
        "word_review_count": int(word_row.total or 0),
        "word_red_count": int(word_row.red or 0),
        "word_yellow_count": int(word_row.yellow or 0),
        "word_green_count": int(word_row.green or 0),
    }


def _session_sentence_ids(result: dict) -> list[int]:
    ids: list[int] = []
    for item in result.get("items") or []:
        item_ids = item.get("sentence_ids")
        if not item_ids and item.get("sentence_id"):
            item_ids = [item["sentence_id"]]
        for sid in item_ids or []:
            if sid:
                ids.append(int(sid))
    return list(dict.fromkeys(ids))


def _hardened_reviewable_sentence_ids(db: Session, sentence_ids: list[int]) -> set[int]:
    if not sentence_ids:
        return set()
    return {
        sid for (sid,) in (
            db.query(Sentence.id)
            .filter(
                Sentence.id.in_(sentence_ids),
                reviewable_sentence_clauses(),
                Sentence.mappings_verified_at >= MAPPING_VERIFICATION_HARDENED_AT,
            )
            .all()
        )
    }


def _drop_unsafe_session_items(result: dict, unsafe_sentence_ids: set[int]) -> None:
    if not unsafe_sentence_ids:
        return
    kept_items = []
    covered_due_ids: set[int] = set()
    for item in result.get("items") or []:
        item_ids = item.get("sentence_ids")
        if not item_ids and item.get("sentence_id"):
            item_ids = [item["sentence_id"]]
        if any(int(sid) in unsafe_sentence_ids for sid in (item_ids or [])):
            continue
        kept_items.append(item)
        covered_due_ids.update(
            int(lid)
            for lid in (item.get("selection_info") or {}).get("due_lemma_ids", [])
            if lid
        )
    result["items"] = kept_items
    result["covered_due_words"] = len(covered_due_ids)


def _ensure_session_mapping_hardened(db: Session, result: dict) -> set[int]:
    """JIT reverify selected legacy-stamped sentences before returning them.

    Session selection is intentionally DB-only for speed, but old
    ``mappings_verified_at`` stamps predate the 2026-05-17 sense-aware
    resolver. Reverify only the concrete selected sentence IDs whose stamps are
    older than that deploy; any row that still is not freshly verified after
    the attempt is unsafe for this response.
    """
    sentence_ids = _session_sentence_ids(result)
    if not sentence_ids:
        return set()

    from app.services.mapping_rescue import reverify_sentences_before

    stats = reverify_sentences_before(
        sentence_ids,
        cutoff=MAPPING_VERIFICATION_HARDENED_AT,
    )
    if stats.sentences_attempted or stats.llm_failures:
        logger.info(
            "Session JIT mapping reverify: attempted=%d passed=%d corrected=%d "
            "unfixable=%d llm_failures=%d",
            stats.sentences_attempted,
            stats.sentences_passed,
            stats.sentences_corrected,
            stats.sentences_unfixable,
            stats.llm_failures,
        )

    db.expire_all()
    safe_ids = _hardened_reviewable_sentence_ids(db, sentence_ids)
    unsafe_ids = set(sentence_ids) - safe_ids
    if unsafe_ids:
        logger.warning(
            "Session JIT mapping reverify removed unsafe sentence IDs: %s",
            sorted(unsafe_ids),
        )
    return unsafe_ids


@router.get("/next-listening")
def next_listening_cards(
    limit: int = Query(10, ge=1, le=50),
    max_words: int = Query(10, ge=3, le=20),
    min_confidence: float = Query(0.6, ge=0.0, le=1.0),
    db: Session = Depends(get_db),
):
    """Get due cards suitable for listening practice.

    Only returns cards where the sentence words (excluding target)
    are well-known enough for the user to focus on aural recognition.
    """
    return get_listening_candidates(
        db, limit=limit, max_word_count=max_words, min_confidence=min_confidence
    )


@router.get("/next-sentences", response_model=SentenceSessionOut)
def next_sentences(
    limit: int = Query(10, ge=1, le=20),
    mode: str = Query("reading"),
    prefetch: bool = Query(False),
    exclude: list[int] = Query(default=[]),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: Session = Depends(get_db),
):
    """Get a sentence-based review session.

    Usually DB-only: session builds from pre-generated sentences. If selected
    rows carry pre-hardening mapping stamps, those specific rows are reverified
    before returning so old resolver mistakes do not leak into new sessions.
    Background warm_sentence_cache generates for uncovered words after.
    """
    context_label = (
        f"GET /api/review/next-sentences mode={mode} "
        f"prefetch={prefetch} limit={limit}"
    )
    set_session_context(db, context_label)
    with db_operation_context(context_label):
        if not prefetch:
            from app.services.automatic_attention import refresh_attention
            refresh_attention(db)
        base_exclude = set(exclude) if exclude else set()
        result = build_session(
            db, limit=limit, mode=mode,
            log_events=not prefetch,
            exclude_sentence_ids=base_exclude or None,
            allow_intro_mutations=not prefetch,
        )

        unsafe_ids = _ensure_session_mapping_hardened(db, result)
        if unsafe_ids:
            # Give the selector one chance to refill with different material. The
            # second result is also hardened; if any selected legacy row cannot be
            # verified, drop that item rather than returning an unsafe sentence.
            result = build_session(
                db, limit=limit, mode=mode,
                log_events=not prefetch,
                exclude_sentence_ids=base_exclude | unsafe_ids,
                allow_intro_mutations=not prefetch,
            )
            unsafe_ids = _ensure_session_mapping_hardened(db, result)
            _drop_unsafe_session_items(result, unsafe_ids)

        # fragment_followup_v1: phrase follow-ups travel with the session so
        # they work offline; each is a word card carrying its phrase.
        followup_cards = []
        for entry in result.pop("followup_fragments", None) or []:
            lemma = db.query(Lemma).filter(Lemma.lemma_id == entry["lemma_id"]).first()
            if lemma is None:
                continue
            card = _wrap_up_card(db, lemma)
            card.fragment = entry["fragment"]
            card.retest_arm = "followup_phrase"
            followup_cards.append(card.model_dump())
        result["followup_fragment_cards"] = followup_cards

        # Listening mode is only for already-learned words — no intro candidates
        if mode == "listening":
            result["intro_candidates"] = []

        # Quran verse cards suspended (2026-04-07) — re-enable by uncommenting
        # if mode == "reading":
        #     try:
        #         from app.services.quran_service import select_verse_cards
        #         result["verse_cards"] = select_verse_cards(db)
        #     except Exception as e:
        #         logging.getLogger(__name__).warning(f"Verse card selection failed: {e}")
        #         result["verse_cards"] = []
        # else:
        #     result["verse_cards"] = []
        result["verse_cards"] = []

        # FastAPI runs BackgroundTasks before dependency finalizers. Commit the
        # request-scoped session here so a flushed write cannot hold SQLite's
        # writer lock throughout warm_sentence_cache.
        try:
            db.commit()
        except Exception:
            logger.exception("next_sentences: failed to commit session build")
            db.rollback()
            raise

        if not prefetch:
            sentence_ids_shown = {
                sid
                for item in result["items"]
                for sid in (item.get("sentence_ids") or ([item.get("sentence_id")] if item.get("sentence_id") else []))
                if sid
            }
            log_interaction(
                event="session_start",
                session_id=result["session_id"],
                review_mode=mode,
                total_due_words=result["total_due_words"],
                covered_due_words=result["covered_due_words"],
                sentence_count=len(sentence_ids_shown),
                card_count=len(result["items"]),
                passage_count=len([i for i in result["items"] if i.get("card_type") == "passage"]),
                fallback_count=len([i for i in result["items"] if not i.get("sentence_id")]),
                intro_candidates=len(result.get("intro_candidates", [])),
                verse_cards=len(result.get("verse_cards", [])),
                selection_diagnostics=result.get("selection_diagnostics", {}),
            )
            # Trigger background generation so next session has more sentences
            from app.services.material_generator import warm_sentence_cache
            background_tasks.add_task(warm_sentence_cache)

        return result


@router.post("/warm-sentences", status_code=202)
def warm_sentences(background_tasks: BackgroundTasks):
    """Pre-generate sentences for words likely in the next session.

    Called by the frontend near the end of a session so the next session
    builds faster (sentences already in DB, no on-demand generation needed).
    Returns 202 immediately; generation runs in background.
    """
    from app.services.material_generator import warm_sentence_cache
    background_tasks.add_task(warm_sentence_cache)
    return {"status": "warming"}


def _is_repeat_followup(db: Session, review_mode: str | None, lemma_id: int) -> bool:
    """A resumed session can offer a phrase follow-up that was already answered."""
    if review_mode != "fragment":
        return False
    from app.services.canonical_resolution import resolve_canonical_lemma_id
    from app.services.word_fragments import recent_followup_exists

    return recent_followup_exists(
        db, resolve_canonical_lemma_id(db, lemma_id), datetime.now(timezone.utc)
    )


def _missed_lemma_ids(result: dict) -> list[int]:
    return sorted({
        w["lemma_id"]
        for w in result.get("word_results", [])
        if w.get("lemma_id") and (w.get("rating") or 3) <= 2
        and not w.get("form_recovery_protected")
    })


def _start_fragment_generation(lemma_ids: list[int]) -> None:
    """fragment_retest_v1 / fragment_followup_v1: stock phrases for words just
    missed. Own thread and session; call only after the review is committed."""
    if not lemma_ids:
        return
    from app.services.background_threads import start_daemon
    from app.services.word_fragments import generate_fragments_for_lemmas

    start_daemon(generate_fragments_for_lemmas, lemma_ids, name="word-fragments")


def _mark_fragment_shown(db: Session, fragment_id: int | None) -> None:
    if not fragment_id:
        return
    from app.services.word_fragments import mark_fragment_shown

    try:
        mark_fragment_shown(db, fragment_id, datetime.now(timezone.utc))
        db.commit()
    except Exception:
        db.rollback()


def _after_sentence_review(
    db: Session,
    result: dict,
    review_mode: str,
    has_sentence: bool,
    fragment_id: int | None,
) -> None:
    if result.get("duplicate"):
        return
    _mark_fragment_shown(db, fragment_id)
    if (review_mode == "reading" and has_sentence) or review_mode == "fragment":
        _start_fragment_generation(_missed_lemma_ids(result))


@router.post("/submit-sentence", response_model=SentenceReviewSubmitOut)
def submit_sentence(body: SentenceReviewSubmitIn, db: Session = Depends(get_db)):
    """Submit a sentence-level review."""
    if _is_repeat_followup(db, body.review_mode, body.primary_lemma_id):
        return {"word_results": [], "duplicate": True}
    result = submit_sentence_review(
        db,
        sentence_id=body.sentence_id,
        sentence_ids=body.sentence_ids,
        primary_lemma_id=body.primary_lemma_id,
        comprehension_signal=body.comprehension_signal,
        missed_lemma_ids=body.missed_lemma_ids,
        confused_lemma_ids=body.confused_lemma_ids,
        confusion_candidate_lemma_ids=body.confusion_candidate_lemma_ids,
        confusion_captures=[c.model_dump() for c in body.confusion_captures],
        response_ms=body.response_ms,
        reading_timing=body.reading_timing.model_dump() if body.reading_timing else None,
        lookup_count=body.lookup_count, audio_play_count=body.audio_play_count,
        parent_card_type=body.parent_card_type,
        session_id=body.session_id,
        review_mode=body.review_mode,
        client_review_id=body.client_review_id,
        word_evidence_protocol_version=body.word_evidence_protocol_version,
        word_review_evidence=[
            evidence.model_dump() for evidence in body.word_review_evidence
        ],
    )

    _after_sentence_review(
        db,
        result,
        review_mode=body.review_mode,
        has_sentence=bool(body.sentence_id or body.sentence_ids),
        fragment_id=body.fragment_id,
    )

    log_interaction(
        event="sentence_review",
        sentence_id=body.sentence_id,
        sentence_ids=body.sentence_ids,
        lemma_id=body.primary_lemma_id,
        comprehension_signal=body.comprehension_signal,
        missed_lemma_ids=body.missed_lemma_ids,
        confused_lemma_ids=body.confused_lemma_ids,
        confusion_candidate_lemma_ids=body.confusion_candidate_lemma_ids,
        confusion_captures_count=len(body.confusion_captures),
        response_ms=body.response_ms,
        session_id=body.session_id,
        review_mode=body.review_mode,
        words_reviewed=len(result.get("word_results", [])),
        collateral_count=len([w for w in result.get("word_results", []) if w.get("credit_type") == "collateral"]),
        word_ratings={w["lemma_id"]: w["rating"] for w in result.get("word_results", []) if "lemma_id" in w and "rating" in w},
        form_recovery_protected_lemma_ids=[
            w["lemma_id"]
            for w in result.get("word_results", [])
            if w.get("form_recovery_protected")
        ],
        reading_timing=body.reading_timing.model_dump() if body.reading_timing else None,
        audio_play_count=body.audio_play_count,
        lookup_count=body.lookup_count,
        parent_card_type=body.parent_card_type,
        rating2_prompt_shown_sentence_word_ids=(
            body.rating2_prompt_shown_sentence_word_ids
        ),
        failure_cause_prompt_shown_sentence_word_ids=(
            body.failure_cause_prompt_shown_sentence_word_ids
        ),
        word_evidence_protocol_version=body.word_evidence_protocol_version,
        word_evidence_count=len(body.word_review_evidence),
        word_evidence_saved=result.get("word_evidence_saved", 0),
        unvocalized_front_count=sum(
            1
            for evidence in body.word_review_evidence
            if not evidence.front_initial_tashkeel_visible
        ),
        tashkeel_front_reveal_count=sum(
            1
            for evidence in body.word_review_evidence
            if (
                not evidence.front_initial_tashkeel_visible
                and evidence.front_ever_tashkeel_visible
            )
        ),
        failure_causes={
            evidence.sentence_word_id: evidence.failure_causes
            for evidence in body.word_review_evidence
            if evidence.failure_causes
        },
    )

    return result


def _compute_forms_translit(forms_json: dict | None) -> dict | None:
    if not forms_json:
        return None
    result = {}
    for key, val in forms_json.items():
        if key == "gender" or key == "verb_form" or not val or not isinstance(val, str):
            continue
        tr = transliterate_arabic(val)
        if tr:
            result[key] = tr
    return result or None


def _lemma_display_transliteration(lemma: Lemma) -> str | None:
    """Prefer transliteration from the current vocalized lemma over stale DB text."""
    if lemma.lemma_ar and lexical_diacritic_count(lemma.lemma_ar) > 0:
        try:
            return transliterate_lemma(lemma.lemma_ar) or lemma.transliteration_ala_lc
        except Exception:
            pass
    if lemma.transliteration_ala_lc:
        return lemma.transliteration_ala_lc
    if lemma.lemma_ar:
        try:
            return transliterate_arabic(lemma.lemma_ar) or None
        except Exception:
            pass
    return None


@router.get("/word-lookup/{lemma_id}")
def word_lookup(lemma_id: int, db: Session = Depends(get_db)):
    """Look up a word's details during sentence review. Returns root family for known-root prediction."""
    lemma = db.query(Lemma).options(joinedload(Lemma.root)).filter(Lemma.lemma_id == lemma_id).first()
    if not lemma:
        raise HTTPException(status_code=404, detail=f"Lemma {lemma_id} not found")

    root_obj = lemma.root

    # Parse grammar features
    grammar_keys = []
    if lemma.grammar_features_json:
        raw = lemma.grammar_features_json
        if isinstance(raw, str):
            import json
            try:
                raw = json.loads(raw)
            except Exception:
                raw = []
        if isinstance(raw, list):
            grammar_keys = [k for k in raw if isinstance(k, str)]

    grammar_details = []
    if grammar_keys:
        rows = db.query(GrammarFeature).filter(GrammarFeature.feature_key.in_(grammar_keys)).all()
        by_key = {r.feature_key: r for r in rows}
        for key in grammar_keys:
            feat = by_key.get(key)
            if feat:
                grammar_details.append({
                    "feature_key": key,
                    "category": feat.category,
                    "label_en": feat.label_en,
                    "label_ar": feat.label_ar,
                })
            else:
                grammar_details.append({
                    "feature_key": key,
                    "category": None,
                    "label_en": key.replace("_", " "),
                    "label_ar": None,
                })

    result = {
        "lemma_id": lemma.lemma_id,
        "lemma_ar": lemma.lemma_ar,
        "gloss_en": lemma.gloss_en,
        "transliteration": _lemma_display_transliteration(lemma),
        "root": root_obj.root if root_obj else None,
        "root_meaning": root_obj.core_meaning_en if root_obj else None,
        "root_id": root_obj.root_id if root_obj else None,
        "pos": lemma.pos,
        "forms_json": lemma.forms_json,
        "example_ar": lemma.example_ar,
        "example_en": lemma.example_en,
        "grammar_details": grammar_details,
        "is_function_word": is_function_word_lemma(
            lemma.lemma_ar_bare, lemma.function_word_override
        ),
        "frequency_rank": lemma.frequency_rank,
        "cefr_level": lemma.cefr_level,
        "memory_hooks_json": lemma.memory_hooks_json,
        "word_category": lemma.word_category,
        "wazn": lemma.wazn,
        "wazn_meaning": lemma.wazn_meaning,
        "forms_translit": lemma.forms_translit_json or _compute_forms_translit(lemma.forms_json),
        "etymology_json": lemma.etymology_json,
        "word_card": lemma.word_card_json,
        "root_family": [],
        "pattern_examples": [],
    }

    if root_obj:
        siblings = (
            db.query(Lemma)
            .filter(Lemma.root_id == root_obj.root_id, Lemma.lemma_id != lemma_id, Lemma.canonical_lemma_id.is_(None))
            .all()
        )
        sibling_ids = [sib.lemma_id for sib in siblings]
        sibling_ulk_map = {}
        if sibling_ids:
            sibling_ulks = (
                db.query(UserLemmaKnowledge)
                .filter(UserLemmaKnowledge.lemma_id.in_(sibling_ids))
                .all()
            )
            sibling_ulk_map = {u.lemma_id: u for u in sibling_ulks}

        for sib in siblings:
            sib_knowledge = sibling_ulk_map.get(sib.lemma_id)
            result["root_family"].append({
                "lemma_id": sib.lemma_id,
                "lemma_ar": sib.lemma_ar,
                "gloss_en": sib.gloss_en,
                "pos": sib.pos,
                "transliteration": _lemma_display_transliteration(sib),
                "state": sib_knowledge.knowledge_state if sib_knowledge else "new",
            })

    # Pattern examples: same-wazn words from roots the user has touched
    if lemma.wazn:
        touched_root_ids = (
            db.query(Lemma.root_id)
            .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
            .filter(Lemma.root_id.isnot(None))
            .distinct()
            .subquery()
        )
        examples = (
            db.query(Lemma, UserLemmaKnowledge.knowledge_state)
            .outerjoin(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
            .filter(
                Lemma.wazn == lemma.wazn,
                Lemma.root_id.in_(touched_root_ids),
                Lemma.lemma_id != lemma.lemma_id,
                Lemma.canonical_lemma_id.is_(None),
            )
            .order_by(
                case(
                    (UserLemmaKnowledge.knowledge_state.in_(["known", "learning"]), 0),
                    else_=1,
                ),
                Lemma.frequency_rank.asc().nullslast(),
            )
            .limit(5)
            .all()
        )
        for ex, ks in examples:
            ex_root = db.query(Root).filter(Root.root_id == ex.root_id).first() if ex.root_id else None
            result["pattern_examples"].append({
                "lemma_id": ex.lemma_id,
                "lemma_ar": ex.lemma_ar,
                "gloss_en": ex.gloss_en,
                "transliteration": _lemma_display_transliteration(ex),
                "root": ex_root.root if ex_root else None,
                "root_meaning": ex_root.core_meaning_en if ex_root else None,
                "knowledge_state": ks,
            })

    log_interaction(
        event="review_word_lookup",
        lemma_id=lemma_id,
        word_ar=lemma.lemma_ar,
        word_en=lemma.gloss_en,
        root=root_obj.root if root_obj else None,
    )

    return result


@router.post("/sync")
def sync_reviews(
    body: BulkSyncIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    results = []
    reviewed_session_id: str | None = None
    fragment_lemma_ids: set[int] = set()

    # Detect glitch batches: >10 reviews from one session with impossibly fast
    # response times (sub-500ms). Return "ok" to clear the client queue but skip
    # processing to prevent FSRS state corruption. (April 1 2026 incident.)
    glitch_ids: set[str] = set()
    sentence_reviews = [r for r in body.reviews if r.type == "sentence"]
    if len(sentence_reviews) > 10:
        session_groups: dict[str, list] = {}
        for r in sentence_reviews:
            sid = r.payload.get("session_id")
            if sid:
                session_groups.setdefault(sid, []).append(r)
        for sid, reviews in session_groups.items():
            if len(reviews) <= 10:
                continue
            fast_count = sum(
                1 for r in reviews
                if isinstance(r.payload.get("response_ms"), (int, float))
                and r.payload["response_ms"] < 500
            )
            if fast_count > 10 and fast_count / len(reviews) > 0.8:
                logger.warning(
                    f"Sync glitch detected: session {sid} has {len(reviews)} reviews, "
                    f"{fast_count} with response_ms < 500ms — skipping batch"
                )
                for r in reviews:
                    glitch_ids.add(r.client_review_id)
                    results.append({"client_review_id": r.client_review_id, "status": "ok"})
                log_interaction(
                    event="sync_glitch_rejected",
                    session_id=sid,
                    review_count=len(reviews),
                    fast_count=fast_count,
                )

    for item in body.reviews:
        if item.client_review_id in glitch_ids:
            continue
        try:
            if item.type == "sentence":
                payload = item.payload
                if _is_repeat_followup(
                    db, payload.get("review_mode"), payload["primary_lemma_id"]
                ):
                    results.append({"client_review_id": item.client_review_id, "status": "duplicate"})
                    continue
                raw_word_evidence = payload.get("word_review_evidence")
                word_review_evidence = (
                    raw_word_evidence
                    if isinstance(raw_word_evidence, list)
                    else []
                )
                result = submit_sentence_review(
                    db,
                    sentence_id=payload.get("sentence_id"),
                    sentence_ids=payload.get("sentence_ids") or [],
                    primary_lemma_id=payload["primary_lemma_id"],
                    comprehension_signal=payload["comprehension_signal"],
                    missed_lemma_ids=payload.get("missed_lemma_ids", []),
                    confused_lemma_ids=payload.get("confused_lemma_ids", []),
                    confusion_candidate_lemma_ids=payload.get("confusion_candidate_lemma_ids", {}),
                    confusion_captures=payload.get("confusion_captures") or [],
                    response_ms=payload.get("response_ms"),
                    reading_timing=payload.get("reading_timing"),
                    lookup_count=payload.get("lookup_count"), audio_play_count=payload.get("audio_play_count"),
                    parent_card_type=payload.get("parent_card_type"),
                    session_id=payload.get("session_id"),
                    review_mode=payload.get("review_mode", "reading"),
                    client_review_id=item.client_review_id,
                    word_evidence_protocol_version=payload.get(
                        "word_evidence_protocol_version"
                    ),
                    word_review_evidence=word_review_evidence,
                )
                status = "duplicate" if result.get("duplicate") else "ok"
                if status != "duplicate":
                    item_mode = payload.get("review_mode", "reading")
                    _mark_fragment_shown(db, payload.get("fragment_id"))
                    if (
                        item_mode == "reading"
                        and (payload.get("sentence_id") or payload.get("sentence_ids"))
                    ) or item_mode == "fragment":
                        fragment_lemma_ids.update(_missed_lemma_ids(result))
                    if payload.get("review_mode", "reading") == "reading":
                        reviewed_session_id = payload.get("session_id") or reviewed_session_id
                    log_interaction(
                        event="sentence_review",
                        sentence_id=payload.get("sentence_id"),
                        sentence_ids=payload.get("sentence_ids") or [],
                        lemma_id=payload["primary_lemma_id"],
                        comprehension_signal=payload["comprehension_signal"],
                        missed_lemma_ids=payload.get("missed_lemma_ids", []),
                        confused_lemma_ids=payload.get("confused_lemma_ids", []),
                        confusion_candidate_lemma_ids=payload.get("confusion_candidate_lemma_ids", {}),
                        response_ms=payload.get("response_ms"),
                        session_id=payload.get("session_id"),
                        review_mode=payload.get("review_mode", "reading"),
                        words_reviewed=len(result.get("word_results", [])),
                        collateral_count=len([w for w in result.get("word_results", []) if w.get("credit_type") == "collateral"]),
                        word_ratings={w["lemma_id"]: w["rating"] for w in result.get("word_results", []) if "lemma_id" in w and "rating" in w},
                        form_recovery_protected_lemma_ids=[
                            w["lemma_id"]
                            for w in result.get("word_results", [])
                            if w.get("form_recovery_protected")
                        ],
                        reading_timing=payload.get("reading_timing"),
                        audio_play_count=payload.get("audio_play_count"),
                        lookup_count=payload.get("lookup_count"),
                        parent_card_type=payload.get("parent_card_type"),
                        rating2_prompt_shown_sentence_word_ids=payload.get(
                            "rating2_prompt_shown_sentence_word_ids"
                        )
                        or [],
                        failure_cause_prompt_shown_sentence_word_ids=payload.get(
                            "failure_cause_prompt_shown_sentence_word_ids"
                        )
                        or [],
                        word_evidence_protocol_version=payload.get(
                            "word_evidence_protocol_version"
                        ),
                        word_evidence_count=len(
                            word_review_evidence
                        ),
                        word_evidence_saved=result.get("word_evidence_saved", 0),
                        source="sync",
                    )
                results.append({"client_review_id": item.client_review_id, "status": status})
            elif item.type == "verse":
                from app.services.quran_service import submit_verse_review
                payload = item.payload
                submit_verse_review(
                    db,
                    verse_id=payload["verse_id"],
                    rating=payload["rating"],
                    session_id=payload.get("session_id"),
                )
                results.append({"client_review_id": item.client_review_id, "status": "ok"})
            else:
                results.append({"client_review_id": item.client_review_id, "status": "error", "error": f"Unknown type: {item.type}"})
        except Exception as e:
            db.rollback()
            results.append({"client_review_id": item.client_review_id, "status": "error", "error": str(e)})
    _start_fragment_generation(sorted(fragment_lemma_ids))
    if reviewed_session_id:
        # Background tasks run before the request session is finalized; release
        # any write lock first so the pass never waits on this request.
        try:
            db.commit()
        except Exception:
            db.rollback()
        from app.services.intake_pass import run_intake_pass
        background_tasks.add_task(run_intake_pass, reviewed_session_id)
    return {"results": results}


def _stamp_intro_shown(db: Session, lemma_id: int):
    """Persist ``experiment_intro_shown_at``, retrying on SQLite lock errors.

    The timestamp gates re-showing of intro, rescue, and struggling-reintro
    cards. A silent rollback re-fires the same card on the next session build
    (observed 2026-05-04 for lemma #2650). Returns the ULK row or None.
    """
    from datetime import datetime
    import time
    from sqlalchemy.exc import OperationalError
    from app.models import UserLemmaKnowledge

    ulk = db.query(UserLemmaKnowledge).filter(
        UserLemmaKnowledge.lemma_id == lemma_id,
    ).first()
    if not ulk:
        return None
    ulk.experiment_intro_shown_at = datetime.utcnow()
    for attempt in range(3):
        try:
            db.commit()
            break
        except OperationalError:
            db.rollback()
            if attempt == 2:
                logging.getLogger(__name__).warning(
                    f"experiment_intro_shown_at failed to persist for lemma {lemma_id} "
                    f"after 3 retries — card may re-fire next session"
                )
                break
            time.sleep(0.1 * (2 ** attempt))
            # Re-attach the dirty change after rollback cleared the session
            ulk = db.query(UserLemmaKnowledge).filter(
                UserLemmaKnowledge.lemma_id == lemma_id,
            ).first()
            if not ulk:
                return None
            ulk.experiment_intro_shown_at = datetime.utcnow()
    return ulk


@router.post("/reintro-result")
def submit_reintro_result(
    body: ReintroResultIn,
    db: Session = Depends(get_db),
):
    """Acknowledge an informational re-introduction card without reviewing it.

    The following sentence is the actual retrieval attempt.  Legacy
    ``remember`` / ``show_again`` values may still arrive from the offline
    queue, but they are intentionally treated as acknowledgements only.

    The ack stamps ``experiment_intro_shown_at`` (no review credit — the
    PR #207 acknowledgement-only invariant holds) so the struggling-reintro
    cooldown in ``build_session`` can suppress the same card re-firing in
    every session of the day.
    """
    _stamp_intro_shown(db, body.lemma_id)

    log_interaction(
        event="reintro_acknowledged",
        lemma_id=body.lemma_id,
        session_id=body.session_id,
        client_review_id=body.client_review_id,
        submitted_result=body.result,
    )

    return {"status": "ok", "result": "acknowledged", "lemma_id": body.lemma_id}


class CardShownIn(PydanticBaseModel):
    """What the user actually sees on screen.

    Logged from the frontend on every card transition so we can reconstruct
    the user's session card-by-card — not just the acks. Without this, intro
    cards re-firing or being skipped were invisible until the user clicked
    Continue (which writes the ack and the only log entry).
    """
    card_type: str  # "intro" | "sentence" | "passage" | "reintro" | "verse" | "grammar" | "wrapup"
    session_id: str | None = None
    lemma_id: int | None = None
    sentence_id: int | None = None
    card_index: int | None = None
    total_cards: int | None = None
    detail: dict | None = None


@router.post("/log-card-shown")
def log_card_shown(body: CardShownIn):
    """Fire-and-forget: record that a card transitioned onto the user's screen."""
    log_interaction(
        event="card_shown",
        card_type=body.card_type,
        session_id=body.session_id,
        lemma_id=body.lemma_id,
        sentence_id=body.sentence_id,
        card_index=body.card_index,
        total_cards=body.total_cards,
        detail=body.detail,
    )
    return {"status": "ok"}


class ExperimentIntroAckIn(PydanticBaseModel):
    lemma_id: int
    session_id: str | None = None


@router.post("/experiment-intro-ack")
def acknowledge_experiment_intro(
    body: ExperimentIntroAckIn,
    db: Session = Depends(get_db),
):
    """Acknowledge that an experiment intro card was shown.

    The intro_shown_at timestamp gates re-showing; a silent rollback would
    cause the same intro to fire on the next session build (observed
    2026-05-04 for lemma #2650 — 3 intros across 3 sessions). Retry on
    OperationalError instead of swallowing it.
    """
    ulk = _stamp_intro_shown(db, body.lemma_id)
    experiment_group = ulk.experiment_group if ulk else None

    log_interaction(
        event="experiment_intro_shown",
        lemma_id=body.lemma_id,
        session_id=body.session_id,
        experiment_group=experiment_group or "intro_ab_card",
    )
    return {"status": "ok", "lemma_id": body.lemma_id}


@router.post("/verse")
def review_verse(body: VerseReviewIn, db: Session = Depends(get_db)):
    """Submit a verse review rating."""
    from app.services.quran_service import submit_verse_review
    return submit_verse_review(db, body.verse_id, body.rating, body.session_id)


def _wrap_up_card(db: Session, lemma: Lemma, is_acquiring: bool = False) -> WrapUpCardOut:
    """Word card with root, pattern, forms, etymology and hook."""
    root_obj = lemma.root
    # Pattern examples for wrap-up (compact, limit 3)
    pe = []
    if lemma.wazn:
        touched_root_ids = (
            db.query(Lemma.root_id)
            .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
            .filter(Lemma.root_id.isnot(None))
            .distinct()
            .subquery()
        )
        examples = (
            db.query(Lemma, UserLemmaKnowledge.knowledge_state)
            .outerjoin(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
            .filter(
                Lemma.wazn == lemma.wazn,
                Lemma.root_id.in_(touched_root_ids),
                Lemma.lemma_id != lemma.lemma_id,
                Lemma.canonical_lemma_id.is_(None),
            )
            .order_by(
                case(
                    (UserLemmaKnowledge.knowledge_state.in_(["known", "learning"]), 0),
                    else_=1,
                ),
                Lemma.frequency_rank.asc().nullslast(),
            )
            .limit(3)
            .all()
        )
        for ex, ks in examples:
            ex_root = db.query(Root).filter(Root.root_id == ex.root_id).first() if ex.root_id else None
            pe.append({
                "lemma_id": ex.lemma_id,
                "lemma_ar": ex.lemma_ar,
                "gloss_en": ex.gloss_en,
                "transliteration": _lemma_display_transliteration(ex),
                "root": ex_root.root if ex_root else None,
                "root_meaning": ex_root.core_meaning_en if ex_root else None,
                "knowledge_state": ks,
            })

    # Root family for wrap-up card
    rf = []
    if root_obj:
        siblings = (
            db.query(Lemma)
            .filter(Lemma.root_id == root_obj.root_id, Lemma.lemma_id != lemma.lemma_id, Lemma.canonical_lemma_id.is_(None))
            .all()
        )
        sibling_ulk = {
            ulk.lemma_id: ulk.knowledge_state
            for ulk in db.query(UserLemmaKnowledge)
            .filter(UserLemmaKnowledge.lemma_id.in_([s.lemma_id for s in siblings]))
            .all()
        } if siblings else {}
        for sib in siblings:
            rf.append({
                "lemma_id": sib.lemma_id,
                "lemma_ar": sib.lemma_ar,
                "gloss_en": sib.gloss_en,
                "transliteration": _lemma_display_transliteration(sib),
                "state": sibling_ulk.get(sib.lemma_id, "new"),
            })

    return WrapUpCardOut(
        lemma_id=lemma.lemma_id,
        lemma_ar=lemma.lemma_ar,
        lemma_ar_bare=lemma.lemma_ar_bare,
        gloss_en=lemma.gloss_en,
        transliteration=_lemma_display_transliteration(lemma),
        pos=lemma.pos,
        forms_json=lemma.forms_json,
        root=root_obj.root if root_obj else None,
        root_meaning=root_obj.core_meaning_en if root_obj else None,
        root_id=root_obj.root_id if root_obj else None,
        etymology_json=lemma.etymology_json,
        memory_hooks_json=lemma.memory_hooks_json,
        wazn=lemma.wazn,
        wazn_meaning=lemma.wazn_meaning,
        forms_translit=lemma.forms_translit_json or _compute_forms_translit(lemma.forms_json),
        pattern_examples=pe,
        is_acquiring=is_acquiring,
        root_family=rf,
    )


@router.post("/wrap-up", response_model=WrapUpOut)
def wrap_up_quiz(body: WrapUpIn, db: Session = Depends(get_db)):
    """Get word-level recall cards for acquiring and missed words in current session."""
    if not body.seen_lemma_ids and not body.missed_lemma_ids:
        return {"cards": []}

    # Acquiring words seen in session
    acquiring_ids: set[int] = set()
    if body.seen_lemma_ids:
        ulks = (
            db.query(UserLemmaKnowledge)
            .filter(
                UserLemmaKnowledge.lemma_id.in_(body.seen_lemma_ids),
                UserLemmaKnowledge.knowledge_state == "acquiring",
            )
            .all()
        )
        acquiring_ids = {u.lemma_id for u in ulks}

    # Missed words (non-function, with active FSRS cards)
    missed_ids: set[int] = set()
    if body.missed_lemma_ids:
        missed_ulks = (
            db.query(UserLemmaKnowledge)
            .filter(
                UserLemmaKnowledge.lemma_id.in_(body.missed_lemma_ids),
                UserLemmaKnowledge.knowledge_state.in_(["learning", "known", "lapsed", "acquiring"]),
            )
            .all()
        )
        # Lemmas with an open exact-surface pilot episode stay out of the
        # bare-recall re-test path — the pilot is still measuring them.
        from app.services.surface_form_experiment import has_open_episode
        now_utc = datetime.now(timezone.utc)
        missed_ids = {
            u.lemma_id for u in missed_ulks if not has_open_episode(u, now_utc)
        } - acquiring_ids

    all_ids = acquiring_ids | missed_ids
    if not all_ids:
        return {"cards": []}

    lemmas = (
        db.query(Lemma)
        .filter(Lemma.lemma_id.in_(all_ids))
        .all()
    )
    # Bare-word recall of function words or proper names is useless — drop them.
    from app.services.sentence_validator import _is_function_word
    lemmas = [
        l for l in lemmas
        if l.word_category != "proper_name"
        and not is_function_word_lemma(
            l.lemma_ar_bare, l.function_word_override
        )
    ]

    cards = []
    # Acquiring words first, then missed
    for lemma in sorted(lemmas, key=lambda l: (l.lemma_id not in acquiring_ids, l.lemma_id)):
        cards.append(_wrap_up_card(db, lemma, lemma.lemma_id in acquiring_ids))

    retest_arm = None
    fragment_id = None
    if body.checkpoint and len(cards) == 1:
        from app.services.missed_word_recovery import open_misses
        from app.services.word_fragments import assign_retest

        card = cards[0]
        retest_arm, fragment = assign_retest(db, card.lemma_id)
        card.retest_arm = retest_arm
        if fragment is not None:
            fragment_id = fragment.id
            card.fragment = {
                "id": fragment.id,
                "arabic": fragment.arabic_text,
                "english": fragment.english_translation,
                "transliteration": fragment.transliteration,
                "target_surface": fragment.target_surface,
            }
        miss = open_misses(db, datetime.now(timezone.utc)).get(card.lemma_id)
        card.extra_support = bool(miss and miss.word_card_misses)

    log_interaction(
        event="wrap_up_quiz",
        session_id=body.session_id,
        card_count=len(cards),
        acquiring_count=len(acquiring_ids),
        missed_count=len(missed_ids),
        checkpoint=body.checkpoint,
        retest_arm=retest_arm,
        fragment_id=fragment_id,
    )

    return {"cards": cards}


@router.post("/recap")
def get_recap_items(body: RecapIn, db: Session = Depends(get_db)):
    """Get sentence-level recap cards for acquisition words from last session."""
    from app.models import Sentence, SentenceWord

    if not body.last_session_lemma_ids:
        return {"items": []}

    # Filter to still-acquiring words
    ulks = (
        db.query(UserLemmaKnowledge)
        .filter(
            UserLemmaKnowledge.lemma_id.in_(body.last_session_lemma_ids),
            UserLemmaKnowledge.knowledge_state == "acquiring",
        )
        .all()
    )
    acquiring_ids = {u.lemma_id for u in ulks}

    if not acquiring_ids:
        return {"items": []}

    # Find sentences for these words (prefer different ones from last session)
    sentence_words = (
        db.query(SentenceWord)
        .filter(SentenceWord.lemma_id.in_(acquiring_ids))
        .all()
    )
    sentence_ids = {sw.sentence_id for sw in sentence_words}

    if not sentence_ids:
        return {"items": []}

    sentences = (
        db.query(Sentence)
        .filter(
            Sentence.id.in_(sentence_ids),
            reviewable_sentence_clauses(),
        )
        .limit(3)
        .all()
    )

    # Build word metadata for each sentence
    all_sw = (
        db.query(SentenceWord)
        .filter(SentenceWord.sentence_id.in_([s.id for s in sentences]))
        .order_by(SentenceWord.position)
        .all()
    )
    sw_by_sent: dict[int, list] = {}
    lemma_ids_needed = set()
    for sw in all_sw:
        sw_by_sent.setdefault(sw.sentence_id, []).append(sw)
        if sw.lemma_id:
            lemma_ids_needed.add(sw.lemma_id)

    lemma_map = {}
    if lemma_ids_needed:
        lemmas = db.query(Lemma).options(joinedload(Lemma.root)).filter(Lemma.lemma_id.in_(lemma_ids_needed)).all()
        lemma_map = {l.lemma_id: l for l in lemmas}

    # Build session items (reuse build_session item format)
    items = []
    for sent in sentences:
        word_dicts = []
        for sw in sw_by_sent.get(sent.id, []):
            lemma = lemma_map.get(sw.lemma_id) if sw.lemma_id else None
            root_obj = lemma.root if lemma else None
            bare = strip_diacritics(sw.surface_form)
            is_func = (
                is_function_word_lemma(
                    lemma.lemma_ar_bare, lemma.function_word_override
                )
                if lemma
                else _is_function_word(bare)
            )
            gloss = lemma.gloss_en if lemma else FUNCTION_WORD_GLOSSES.get(bare)
            word_dicts.append({
                "lemma_id": sw.lemma_id,
                "surface_form": sw.surface_form,
                "gloss_en": gloss,
                "is_function_word": is_func,
                "root": root_obj.root if root_obj else None,
                "root_meaning": root_obj.core_meaning_en if root_obj else None,
                "root_id": root_obj.root_id if root_obj else None,
            })

        # Determine primary lemma from acquiring words in this sentence
        primary_lid = None
        for sw in sw_by_sent.get(sent.id, []):
            if sw.lemma_id in acquiring_ids:
                primary_lid = sw.lemma_id
                break
        if primary_lid is None and word_dicts:
            primary_lid = word_dicts[0].get("lemma_id")

        primary_lemma = lemma_map.get(primary_lid) if primary_lid else None

        items.append({
            "sentence_id": sent.id,
            "arabic_text": sent.arabic_text,
            "english_translation": sent.english_translation,
            "transliteration": sent.transliteration,
            "audio_url": sent.audio_url,
            "primary_lemma_id": primary_lid or 0,
            "primary_lemma_ar": primary_lemma.lemma_ar if primary_lemma else "",
            "primary_gloss_en": primary_lemma.gloss_en if primary_lemma else "",
            "words": word_dicts,
            "is_recap": True,
        })

    return {"items": items, "recap_word_count": len(acquiring_ids)}


@router.get("/confusion-help/{lemma_id}", response_model=ConfusionAnalysisOut)
def confusion_help(
    lemma_id: int,
    surface_form: str = Query(...),
    db: Session = Depends(get_db),
):
    """Analyze why a word was confusing — morphological complexity or visual similarity."""
    from app.services.confusion_service import analyze_confusion

    result = analyze_confusion(db, lemma_id, surface_form)
    if result.get("error"):
        raise HTTPException(status_code=404, detail=result["error"])

    log_interaction(
        event="confusion_help",
        lemma_id=lemma_id,
        surface_form=surface_form,
        confusion_type=result.get("confusion_type"),
        similar_count=len(result.get("similar_words", [])),
        similar_lemma_ids=[w.get("lemma_id") for w in result.get("similar_words", [])],
        similar_reasons=[
            {"lemma_id": w.get("lemma_id"), "reason": w.get("match_reason")}
            for w in result.get("similar_words", [])
        ],
        phonetic_lemma_ids=[w.get("lemma_id") for w in result.get("phonetic_similar", [])],
        has_decomposition=result.get("decomposition") is not None,
        morph_category=(result.get("morphology") or {}).get("category"),
    )

    return result


@router.post("/undo-sentence")
def undo_sentence(
    body: dict,
    db: Session = Depends(get_db),
):
    """Undo a previously submitted sentence review, restoring pre-review FSRS state."""
    client_review_id = body.get("client_review_id")
    if not client_review_id:
        raise HTTPException(400, "client_review_id required")

    result = undo_sentence_review(db, client_review_id)

    if result["undone"]:
        log_interaction(
            event="review_undone",
            client_review_id=client_review_id,
            reviews_removed=result["reviews_removed"],
        )

    return result


@router.get("/session-summary/{session_id}", response_model=SessionSummaryOut)
def get_session_summary(session_id: str, db: Session = Depends(get_db)):
    """Return per-word journey data and sentence stats for a completed session."""
    review_logs = (
        db.query(ReviewLog, Lemma.lemma_ar, Lemma.gloss_en)
        .join(Lemma, Lemma.lemma_id == ReviewLog.lemma_id)
        .filter(ReviewLog.session_id == session_id)
        .filter(ReviewLog.credit_type == "primary")
        .order_by(ReviewLog.id)
        .all()
    )

    # Deduplicate by lemma_id: first review's old state, last review's new state
    lemma_first: dict[int, dict] = {}
    lemma_last: dict[int, dict] = {}
    for rl, lemma_ar, gloss_en in review_logs:
        lid = rl.lemma_id
        log_json = rl.fsrs_log_json or {}
        entry = {
            "lemma_id": lid,
            "lemma_ar": lemma_ar,
            "gloss_en": gloss_en,
            "is_acquisition": rl.is_acquisition,
            "log_json": log_json,
        }
        if lid not in lemma_first:
            lemma_first[lid] = entry
        lemma_last[lid] = entry

    word_journeys = []
    for lid, first in lemma_first.items():
        last = lemma_last[lid]
        first_json = first["log_json"]
        last_json = last["log_json"]

        old_state = first_json.get("pre_knowledge_state", "")
        if last["is_acquisition"]:
            new_state = last_json.get("state", "acquiring")
            graduated = last_json.get("graduated", False)
            old_box = first_json.get("acquisition_box_before")
            new_box = last_json.get("acquisition_box_after")
            if graduated:
                new_state = "learning"
                new_box = None
        else:
            new_state = last_json.get("state", "")
            graduated = False
            old_box = None
            new_box = None

        word_journeys.append(WordJourneyItem(
            lemma_id=lid,
            lemma_ar=first["lemma_ar"],
            gloss_en=first["gloss_en"],
            old_state=old_state,
            new_state=new_state,
            graduated=graduated,
            old_box=old_box,
            new_box=new_box,
        ))

    # Sentence-level stats
    sentence_logs = (
        db.query(SentenceReviewLog)
        .filter(SentenceReviewLog.session_id == session_id)
        .all()
    )
    sentence_count = len(sentence_logs)
    sentences_understood = sum(1 for s in sentence_logs if s.comprehension == "understood")
    sentences_partial = sum(1 for s in sentence_logs if s.comprehension == "partial")
    sentences_no_idea = sum(1 for s in sentence_logs if s.comprehension == "no_idea")
    response_times = [s.response_ms for s in sentence_logs if s.response_ms is not None]
    avg_response_ms = sum(response_times) / len(response_times) if response_times else None
    activity = _session_activity_counts(db, session_id)

    return SessionSummaryOut(
        word_journeys=word_journeys,
        sentence_count=sentence_count,
        sentences_understood=sentences_understood,
        sentences_partial=sentences_partial,
        sentences_no_idea=sentences_no_idea,
        avg_response_ms=avg_response_ms,
        **activity,
    )


@router.get("/sprint", response_model=SprintProgressOut | None)
def get_sprint_progress(db: Session = Depends(get_db)):
    from app.services.sprint_progress import sprint_progress
    return sprint_progress(db)


@router.get("/today", response_model=TodayProgressOut)
def get_today_progress(db: Session = Depends(get_db)):
    """Cumulative figures for the current UTC day (the between-batch card)."""
    from app.services.today_progress import today_progress
    return today_progress(db)


@router.get("/session-end/{session_id}", response_model=SessionEndOut)
def get_session_end(session_id: str, db: Session = Depends(get_db)):
    """Lightweight endpoint returning everything the session-end card needs in one call."""
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # --- Word journeys (same logic as get_session_summary) ---
    review_logs = (
        db.query(ReviewLog, Lemma.lemma_ar, Lemma.gloss_en)
        .join(Lemma, Lemma.lemma_id == ReviewLog.lemma_id)
        .filter(ReviewLog.session_id == session_id, ReviewLog.credit_type == "primary")
        .order_by(ReviewLog.id)
        .all()
    )

    lemma_first: dict[int, dict] = {}
    lemma_last: dict[int, dict] = {}
    for rl, lemma_ar, gloss_en in review_logs:
        lid = rl.lemma_id
        entry = {
            "lemma_id": lid, "lemma_ar": lemma_ar, "gloss_en": gloss_en,
            "is_acquisition": rl.is_acquisition, "log_json": rl.fsrs_log_json or {},
        }
        if lid not in lemma_first:
            lemma_first[lid] = entry
        lemma_last[lid] = entry

    word_journeys = []
    for lid, first in lemma_first.items():
        last = lemma_last[lid]
        first_json, last_json = first["log_json"], last["log_json"]
        old_state = first_json.get("pre_knowledge_state", "")
        if last["is_acquisition"]:
            new_state = last_json.get("state", "acquiring")
            graduated = last_json.get("graduated", False)
            old_box = first_json.get("acquisition_box_before")
            new_box = last_json.get("acquisition_box_after")
            if graduated:
                new_state = "learning"
                new_box = None
        else:
            new_state = last_json.get("state", "")
            graduated = False
            old_box = new_box = None

        word_journeys.append(WordJourneyItem(
            lemma_id=lid, lemma_ar=first["lemma_ar"], gloss_en=first["gloss_en"],
            old_state=old_state, new_state=new_state, graduated=graduated,
            old_box=old_box, new_box=new_box,
        ))

    # --- Sentence stats for this session ---
    sent_row = (
        db.query(
            func.count(SentenceReviewLog.id).label("cnt"),
            func.sum(case((SentenceReviewLog.comprehension == "understood", 1), else_=0)).label("understood"),
            func.sum(case((SentenceReviewLog.comprehension == "partial", 1), else_=0)).label("partial"),
            func.sum(case((SentenceReviewLog.comprehension == "no_idea", 1), else_=0)).label("no_idea"),
            func.avg(SentenceReviewLog.response_ms).label("avg_ms"),
        )
        .filter(SentenceReviewLog.session_id == session_id)
        .first()
    )
    sentence_count = sent_row.cnt or 0
    sentences_understood = sent_row.understood or 0
    sentences_partial = sent_row.partial or 0
    sentences_no_idea = sent_row.no_idea or 0
    avg_response_ms = round(sent_row.avg_ms, 1) if sent_row.avg_ms else None
    activity = _session_activity_counts(db, session_id)

    # --- Known count + reviews today (simple counts) ---
    known_count = count_known_words(db)
    reviews_today = (
        db.query(func.count(ReviewLog.id))
        .filter(ReviewLog.reviewed_at >= today_start)
        .scalar() or 0
    )
    graduated_today_count = (
        db.query(func.count(UserLemmaKnowledge.id))
        .filter(UserLemmaKnowledge.graduated_at >= today_start)
        .scalar() or 0
    )

    # --- Pipeline box counts (just counts, no word lists) ---
    box_counts = (
        db.query(
            UserLemmaKnowledge.acquisition_box,
            func.count(UserLemmaKnowledge.id),
        )
        .filter(UserLemmaKnowledge.knowledge_state == "acquiring")
        .group_by(UserLemmaKnowledge.acquisition_box)
        .all()
    )
    box_map = {box: cnt for box, cnt in box_counts}

    # --- Historical avg response time (from recent sessions) ---
    recent_avg = (
        db.query(func.avg(SentenceReviewLog.response_ms))
        .filter(
            SentenceReviewLog.session_id != session_id,
            SentenceReviewLog.response_ms.isnot(None),
            SentenceReviewLog.response_ms < 300_000,
            SentenceReviewLog.reviewed_at >= now - timedelta(days=30),
        )
        .scalar()
    )
    historical_avg_response_ms = round(float(recent_avg), 1) if recent_avg else None

    from app.routers.stats import (
        _count_due_cards,
        _count_fsrs_cleared_today,
        _get_daily_goal,
        _get_graduated_today,
        _get_introduced_words_today,
        _get_retention_stats,
    )
    _, fsrs_due, acquisition_due = _count_due_cards(db, now)
    fsrs_reviewed_today = _count_fsrs_cleared_today(db, today_start, now)
    graduated_today = _get_graduated_today(db)
    introduced_words_today = _get_introduced_words_today(db)
    retention_7d = _get_retention_stats(db, 7)
    daily_goal = _get_daily_goal(db)

    return SessionEndOut(
        word_journeys=word_journeys,
        sentence_count=sentence_count,
        sentences_understood=sentences_understood,
        sentences_partial=sentences_partial,
        sentences_no_idea=sentences_no_idea,
        avg_response_ms=avg_response_ms,
        **activity,
        known_count=known_count,
        reviews_today=reviews_today,
        fsrs_reviewed_today=fsrs_reviewed_today,
        fsrs_due=fsrs_due,
        acquisition_due=acquisition_due,
        retention_7d_pct=retention_7d.retention_pct,
        graduated_today_count=graduated_today_count,
        pipeline_box_1=box_map.get(1, 0),
        pipeline_box_2=box_map.get(2, 0),
        pipeline_box_3=box_map.get(3, 0),
        historical_avg_response_ms=historical_avg_response_ms,
        top_partial_roots=[],
        graduated_today=graduated_today,
        introduced_words_today=introduced_words_today,
        daily_goal=daily_goal,
    )
