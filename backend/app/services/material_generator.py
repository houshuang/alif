"""Shared material generation: sentences + audio for words.

Used by both learn.py (word introduction) and ocr_service.py (post-import).
"""

import asyncio
import fcntl
import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import exists, func
from sqlalchemy.orm import aliased

from app.database import SessionLocal, db_operation_context
from app.services.attention_policy import maintenance_clause, excluded_lemma_ids
from app.models import Lemma, Sentence, SentenceWord, Story, UserLemmaKnowledge
from app.services.fsrs_service import parse_json_column
from app.services.sentence_eligibility import (
    has_current_mapping_verification,
    reviewable_sentence_clauses,
)

logger = logging.getLogger(__name__)


# Default path is the bounded legacy generate-then-validate flow. The
# tool-enabled self-correcting Sonnet session is still available for experiments
# by setting ALIF_USE_LEGACY_BATCH=0, but production logs on 2026-05-12 showed
# repeated empty structured results that spent full Claude Code sessions without
# producing sentences.
def _use_legacy_batch() -> bool:
    raw = os.environ.get("ALIF_USE_LEGACY_BATCH", "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _allow_legacy_batch_fallback() -> bool:
    return os.environ.get("ALIF_ALLOW_LEGACY_BATCH_FALLBACK", "").strip() == "1"


def _self_correct_batch_timeout(group_size: int) -> int:
    raw = os.environ.get("ALIF_SELF_CORRECT_BATCH_TIMEOUT", "").strip()
    if raw:
        try:
            return max(30, int(raw))
        except ValueError:
            logger.warning("Ignoring invalid ALIF_SELF_CORRECT_BATCH_TIMEOUT=%r", raw)
    if group_size >= 5:
        return 300
    if group_size >= 2:
        return 180
    return 120


def _material_update_lock_path() -> Path:
    return Path(os.environ.get("ALIF_UPDATE_MATERIAL_LOCK", "/tmp/alif-update-material.lock"))


def _try_acquire_material_update_lock():
    """Acquire the shared material-pipeline lock, or return None if busy."""
    lock_path = _material_update_lock_path()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


def _release_material_update_lock(handle) -> None:
    try:
        fcntl.flock(handle, fcntl.LOCK_UN)
    finally:
        handle.close()


# Prevent concurrent warm_sentence_cache runs from overlapping prefetches
_warm_cache_lock = threading.Lock()


# After this many consecutive 0-result generation attempts, skip the lemma
# for BACKOFF_DURATION to avoid wasting LLM calls on chronically-failing words.
GENERATION_BACKOFF_THRESHOLD = 3
GENERATION_BACKOFF_DURATION = timedelta(days=7)

# Acquiring words are already in active study. If any of them have thin or
# missing reviewable sentence coverage, they should outrank speculative
# pre-generation for future introductions.
ACQUIRING_RESCUE_SENTENCE_TARGET = 3
FORM_RECOVERY_SENTENCE_TARGET = 2
MAINTENANCE_PASSAGE_RECENT_WINDOW = timedelta(hours=12)
# Minimum pool of due, comfortable words needed before a cohesive passage is worth
# building (below this the generator would have to force word-salad).
MAINTENANCE_PASSAGE_MIN_DUE_TARGETS = 6
# "Comfortable" = FSRS stability at/above this many days. Matches the experiment
# design threshold (experiment-passage-reading-speed.md) and the 2026-06-03
# efficacy re-run, which found passages maintain high-stability words as well as
# single sentences (research/analysis-2026-06-03-passage-efficacy.md).
MAINTENANCE_PASSAGE_MIN_STABILITY_DAYS = 7.0
# Roughly how many due comfortable words one passage exercises in flow. The
# per-window cap scales with supply / this.
MAINTENANCE_PASSAGE_DUE_PER_PASSAGE = 6
# Floor preserves the prior cap whenever a viable pool exists; ceiling bounds LLM
# spend per window.
MAINTENANCE_PASSAGE_MAX_RECENT_FLOOR = 2
MAINTENANCE_PASSAGE_MAX_RECENT_CEILING = 12
# One app open used to create at most one passage, which made a quality change
# impossible to evaluate quickly. Fill a bounded slice of the current deficit
# per warm-cache run; the 12-hour cap remains the global cost/concurrency brake.
MAINTENANCE_PASSAGE_MAX_PER_WARM_RUN = 3


def _maintenance_passage_window_cap(high_stability_due: int) -> int:
    """How many maintenance passages may be generated per RECENT_WINDOW given the
    current supply of due, comfortable (high-stability) maintenance words.

    Demand-scaled: ~one passage per DUE_PER_PASSAGE due comfortable words, with a
    floor (don't regress below the prior flat cap when there's a viable pool) and
    a ceiling (bound LLM spend). Returns 0 when the pool is too thin to build a
    cohesive passage without forcing word-salad.
    """
    if high_stability_due < MAINTENANCE_PASSAGE_MIN_DUE_TARGETS:
        return 0
    scaled = high_stability_due // MAINTENANCE_PASSAGE_DUE_PER_PASSAGE
    return max(
        MAINTENANCE_PASSAGE_MAX_RECENT_FLOOR,
        min(MAINTENANCE_PASSAGE_MAX_RECENT_CEILING, scaled),
    )
MULTI_TARGET_VERIFY_BATCH_SIZE = max(
    1, int(os.environ.get("ALIF_MULTI_TARGET_VERIFY_BATCH_SIZE", "10"))
)


def active_sentence_counts_by_lemma(db, lemma_ids: list[int]) -> dict[int, int]:
    """Count reviewable sentences containing each lemma.

    This intentionally counts by ``sentence_words`` rather than
    ``sentences.target_lemma_id``. Multi-target and collateral sentences are
    valid review material for an acquiring lemma even when another lemma is the
    primary target.
    """
    if not lemma_ids:
        return {}
    UnmappedSentenceWord = aliased(SentenceWord)
    no_unmapped_words = ~exists().where(
        UnmappedSentenceWord.sentence_id == Sentence.id,
        UnmappedSentenceWord.lemma_id.is_(None),
    )

    rows = (
        db.query(SentenceWord.lemma_id, func.count(func.distinct(Sentence.id)))
        .join(Sentence, Sentence.id == SentenceWord.sentence_id)
        .filter(
            SentenceWord.lemma_id.in_(lemma_ids),
            Sentence.is_active == True,  # noqa: E712
            no_unmapped_words,
            has_current_mapping_verification(),
        )
        .group_by(SentenceWord.lemma_id)
        .all()
    )
    return {int(lid): int(count) for lid, count in rows}


def acquiring_material_gaps(db, limit: int = 40) -> list[dict]:
    """Return acquiring lemmas that need more active reviewable sentences.

    The generation queues use this as a priority rescue lane. It is deliberately
    broader than due-date tier backfill: all acquiring words below the target
    are eligible, with overdue and zero-material words sorted first.
    """
    from app.services.sentence_validator import is_function_word_lemma

    rows = (
        db.query(Lemma, UserLemmaKnowledge)
        .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
        .filter(
            maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring",
            Lemma.canonical_lemma_id.is_(None),
            Lemma.gloss_en.isnot(None),
            func.length(func.trim(Lemma.gloss_en)) > 0,
            (
                Lemma.word_category.is_(None)
                | Lemma.word_category.notin_(["proper_name", "onomatopoeia"])
            ),
        )
        .all()
    )
    if not rows:
        return []

    rows = [
        (lemma, ulk)
        for lemma, ulk in rows
        if not is_function_word_lemma(
            lemma.lemma_ar_bare, lemma.function_word_override
        )
    ]
    if not rows:
        return []

    lemma_ids = [lemma.lemma_id for lemma, _ulk in rows]
    active_counts = active_sentence_counts_by_lemma(db, lemma_ids)
    now_ts = datetime.now(timezone.utc).timestamp()

    def _ts(dt, fallback: float) -> float:
        if dt is None:
            return fallback
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()

    gaps: list[tuple[tuple, dict]] = []
    for lemma, ulk in rows:
        existing = active_counts.get(lemma.lemma_id, 0)
        target = ACQUIRING_RESCUE_SENTENCE_TARGET
        needed = target - existing
        if needed <= 0:
            continue

        due_ts = _ts(ulk.acquisition_next_due, float("inf"))
        started_ts = _ts(
            ulk.acquisition_started_at
            or ulk.entered_acquiring_at
            or ulk.introduced_at,
            float("inf"),
        )
        gap = {
            "lemma_id": lemma.lemma_id,
            "lemma_ar": lemma.lemma_ar,
            "lemma_ar_bare": lemma.lemma_ar_bare,
            "gloss_en": lemma.gloss_en or "",
            "pos": lemma.pos or "",
            "root_id": lemma.root_id,
            "due_str": (
                ulk.acquisition_next_due.isoformat()
                if ulk.acquisition_next_due
                else "none"
            ),
            "existing": existing,
            "needed": needed,
            "tier": 0,
            "backfill_target": target,
            "source": "acquiring_rescue",
        }
        gaps.append((
            (
                0 if due_ts <= now_ts else 1,
                0 if existing == 0 else 1,
                due_ts,
                started_ts,
                lemma.frequency_rank if lemma.frequency_rank is not None else 1_000_000,
                lemma.lemma_id,
            ),
            gap,
        ))

    gaps.sort(key=lambda item: item[0])
    return [gap for _sort_key, gap in gaps[:limit]]


def form_recovery_material_gaps(db, limit: int = 20) -> list[dict]:
    """Return open recovery surfaces with thin non-trigger inventory."""
    from app.services.confusion_service import normalize_surface_form
    from app.services.form_recovery_service import open_form_recovery_episodes

    rows = (
        db.query(Lemma, UserLemmaKnowledge)
        .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
        .filter(
            maintenance_clause(), UserLemmaKnowledge.knowledge_state != "suspended",
            Lemma.canonical_lemma_id.is_(None),
        )
        .all()
    )
    gaps: list[dict] = []
    for lemma, knowledge in rows:
        episodes = open_form_recovery_episodes(knowledge)
        if not episodes:
            continue
        episode = sorted(
            episodes,
            key=lambda item: str(item.get("opened_at") or ""),
        )[0]
        desired_surface = str(episode.get("surface_form") or "").strip()
        desired_key = normalize_surface_form(desired_surface)
        if not desired_key:
            continue
        trigger_sentence_ids = {
            trigger.get("sentence_id")
            for trigger in episode.get("triggers") or []
        }
        RecoverySentenceWord = aliased(SentenceWord)
        existing_surfaces = (
            db.query(
                RecoverySentenceWord.surface_form,
                RecoverySentenceWord.sentence_id,
            )
            .join(Sentence, Sentence.id == RecoverySentenceWord.sentence_id)
            .filter(
                RecoverySentenceWord.lemma_id == lemma.lemma_id,
                reviewable_sentence_clauses(),
            )
            .all()
        )
        exact_count = sum(
            1
            for surface, sentence_id in existing_surfaces
            if (
                sentence_id not in trigger_sentence_ids
                and normalize_surface_form(surface) == desired_key
            )
        )
        needed = FORM_RECOVERY_SENTENCE_TARGET - exact_count
        if needed > 0:
            gaps.append({
                "lemma_id": lemma.lemma_id,
                "surface_form": desired_surface,
                "normalized_surface": desired_key,
                "needed": needed,
                "opened_at": str(episode.get("opened_at") or ""),
            })
    gaps.sort(key=lambda item: (item["opened_at"], item["lemma_id"]))
    return gaps[:limit]


def record_generation_result(db, lemma_id: int, sentences_generated: int) -> None:
    """Track per-lemma generation success/failure for the backoff filter.

    Resets on any success. After ``GENERATION_BACKOFF_THRESHOLD`` consecutive
    failures, sets ``generation_backoff_until = now + GENERATION_BACKOFF_DURATION``.
    Pre-intro words without a ULK row are silently skipped — the backfill loop
    only operates on lemmas that already have knowledge state.

    Own-transaction: commits on exit so the caller doesn't need to manage
    session state. Safe to call with a fresh session after long LLM work.
    """
    ulk = (
        db.query(UserLemmaKnowledge)
        .filter(UserLemmaKnowledge.lemma_id == lemma_id)
        .first()
    )
    if ulk is None:
        return
    if sentences_generated > 0:
        if ulk.generation_failed_count or ulk.generation_backoff_until:
            ulk.generation_failed_count = 0
            ulk.generation_backoff_until = None
            db.commit()
        return
    ulk.generation_failed_count = (ulk.generation_failed_count or 0) + 1
    if ulk.generation_failed_count >= GENERATION_BACKOFF_THRESHOLD:
        ulk.generation_backoff_until = datetime.utcnow() + GENERATION_BACKOFF_DURATION
    db.commit()


def lemmas_on_backoff(db, lemma_ids: list[int]) -> set[int]:
    """Return the subset of ``lemma_ids`` whose generation backoff is still active."""
    if not lemma_ids:
        return set()
    now = datetime.utcnow()
    rows = (
        db.query(UserLemmaKnowledge.lemma_id)
        .filter(
            UserLemmaKnowledge.lemma_id.in_(lemma_ids),
            UserLemmaKnowledge.generation_backoff_until.isnot(None),
            UserLemmaKnowledge.generation_backoff_until > now,
        )
        .all()
    )
    return {r[0] for r in rows}


class _SelfCorrectBatchResult:
    """Minimal duck-type of ``BatchWordSentenceResult``.

    The downstream loop in ``batch_generate_material`` only accesses
    ``target_index``, ``arabic``, ``english``, ``transliteration``. Keeping
    this as a bare shim avoids importing the pydantic model (which adds an
    otherwise-unneeded validation pass) and lets us add fields later without
    reshaping the LLM layer's schema.
    """

    __slots__ = ("target_index", "arabic", "english", "transliteration")

    def __init__(self, target_index: int, arabic: str, english: str, transliteration: str) -> None:
        self.target_index = target_index
        self.arabic = arabic
        self.english = english
        self.transliteration = transliteration


def _generate_via_self_correct(
    targets: list[dict],
    count_per_word: int,
    log_dir: Path | None = None,
) -> list[_SelfCorrectBatchResult]:
    """Run the self-correcting batch generator and adapt the output.

    Returns a flat list with ``target_index`` wired so the existing
    deterministic validation + mapping loop in ``batch_generate_material``
    can consume it unchanged. Targets with no returned sentences are simply
    absent from the list — the loop's per-target coverage tracker handles
    them by reporting the lemma_id in ``words_failed``.

    Emits ``batch_self_correct_returned`` on success and
    ``batch_self_correct_empty`` when the CLI returns no result. Without
    these, the new generation path (default since 2026-04-20) has no
    measurable success rate — only failures were logged previously.
    """
    from app.services.llm import claude_cli_temporarily_disabled
    from app.services.sentence_self_correct import generate_sentences_self_correct_batch
    from app.config import settings as _settings
    import time as _time

    target_ids = [t["lemma_id"] for t in targets]
    if claude_cli_temporarily_disabled():
        raise RuntimeError("claude CLI temporarily disabled")

    started = _time.time()
    try:
        res = generate_sentences_self_correct_batch(
            target_lemma_ids=target_ids,
            db_path=_settings.database_url.replace("sqlite:///", ""),
            needed_per_target=count_per_word,
            max_budget_usd=max(0.2, 0.1 * len(target_ids)),
            timeout=_self_correct_batch_timeout(len(target_ids)),
        )
    except RuntimeError as exc:
        elapsed = _time.time() - started
        msg = str(exc)
        # ClaudeCLIError is wrapped to RuntimeError by the limbic helper.
        # Empty-response failures are the dominant failure mode (596 since
        # 2026-04-20) and we want them explicitly tagged so retry/diagnosis
        # work has a stable event to query.
        is_empty = msg.startswith("empty response") or "empty response" in msg
        if log_dir is not None:
            _log_pipeline(log_dir, {
                "event": "batch_self_correct_empty" if is_empty
                         else "batch_self_correct_error",
                "target_lemma_ids": target_ids,
                "group_size": len(target_ids),
                "needed_per_target": count_per_word,
                "elapsed_s": round(elapsed, 1),
                "error": msg[:200],
            })
        raise

    elapsed = _time.time() - started
    out: list[_SelfCorrectBatchResult] = []
    idx_by_tid = {tid: i for i, tid in enumerate(target_ids)}
    for tid, sentences in res.sentences_by_target.items():
        target_index = idx_by_tid.get(tid, -1)
        if target_index < 0:
            continue
        for s in sentences:
            out.append(_SelfCorrectBatchResult(
                target_index=target_index,
                arabic=s.arabic,
                english=s.english,
                transliteration=s.transliteration,
            ))

    if log_dir is not None:
        per_target_counts = {
            tid: len(res.sentences_by_target.get(tid, [])) for tid in target_ids
        }
        _log_pipeline(log_dir, {
            "event": "batch_self_correct_returned",
            "target_lemma_ids": target_ids,
            "group_size": len(target_ids),
            "needed_per_target": count_per_word,
            "sentences_returned": len(out),
            "per_target_counts": per_target_counts,
            "targets_with_zero": [
                tid for tid, n in per_target_counts.items() if n == 0
            ],
            "cost_usd": round(getattr(res, "cost_usd", 0.0), 4),
            "turns": getattr(res, "turns", 0),
            "elapsed_s": round(elapsed, 1),
        })
    return out


def _generate_via_legacy_batch(
    targets: list[dict],
    sample: list[dict],
    avoid_words: list[str] | None,
    count_per_word: int,
    model_override: str,
    log_dir: Path | None = None,
) -> list:
    """Generate batch sentences through the API-backed legacy path.

    This path routes through ``generate_completion()``, so a Claude CLI quota
    failure can fall back to GPT/Anthropic APIs. It is intentionally kept as a
    fallback for the tool-enabled self-correct path, which cannot run without
    Claude Code CLI.
    """
    from app.services.llm import generate_sentences_for_words

    target_words_for_llm = [
        {"arabic": t["clean_target"], "english": t["gloss_en"], "context_ar": t.get("context_ar")}
        for t in targets
    ]
    results = generate_sentences_for_words(
        target_words=target_words_for_llm,
        known_words=sample,
        count_per_word=count_per_word + 1,  # request extras for validation failures
        difficulty_hint="simple",
        model_override=model_override,
        avoid_words=avoid_words,
        max_words=10,
    )
    if log_dir is not None:
        _log_pipeline(log_dir, {
            "event": "batch_legacy_returned",
            "target_lemma_ids": [t["lemma_id"] for t in targets],
            "group_size": len(targets),
            "needed_per_target": count_per_word,
            "sentences_returned": len(results),
        })
    return results


def _log_pipeline(log_dir: Path, entry: dict) -> None:
    """Append a generation pipeline event to JSONL log."""
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"generation_pipeline_{datetime.now():%Y-%m-%d}.jsonl"
        entry["ts"] = datetime.now().isoformat()
        with open(log_file, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def generate_material_for_word(lemma_id: int, needed: int = 2, model_override: str = "claude_sonnet") -> int:
    """Background task: generate sentences + audio for a word.

    Uses a generate-then-write pattern to avoid holding the DB lock during
    LLM calls (which can take 15-30s via Claude CLI). Three phases:
    1. DB read: load all needed data, close DB
    2. LLM generation + validation: no DB lock held
    3. DB write: open fresh session, write results, close (milliseconds)

    Default path (ALIF_USE_LEGACY_BATCH unset): uses the bounded legacy
    generate-then-validate flow. Set ALIF_USE_LEGACY_BATCH=0 to exercise the
    tool-enabled self-correct batch generator after it is fixed.
    """
    if not _use_legacy_batch():
        result = batch_generate_material(
            [lemma_id], count_per_word=needed, model_override=model_override,
        )
        return int(result.get("generated", 0))

    from app.services.llm import generate_sentences_batch, AllProvidersFailed
    from app.services.sentence_generator import (
        get_content_word_counts,
        get_avoid_words,
        sample_known_words_weighted,
        build_at_risk_boost_map,
        KNOWN_SAMPLE_SIZE,
    )
    from app.services.sentence_validator import (
        apply_corrections,
        build_comprehensive_lemma_lookup,
        build_lemma_lookup,
        map_tokens_to_lemmas,
        refresh_target_mapping_flags,
        sanitize_arabic_word,
        strip_diacritics,
        tokenize_display,
        validate_sentence,
        verify_and_correct_mappings_llm,
    )
    from app.services.word_selector import get_sentence_difficulty_params

    # ── Phase 1: DB read ──
    db = SessionLocal()
    try:
        if lemma_id in excluded_lemma_ids(db):
            return 0
        lemma = db.query(Lemma).filter(Lemma.lemma_id == lemma_id).first()
        if not lemma:
            return 0
        # Snapshot lemma data for use after DB close
        lemma_ar = lemma.lemma_ar
        lemma_ar_bare = lemma.lemma_ar_bare
        gloss_en = lemma.gloss_en or ""
        target_lemma_id = lemma.lemma_id
        # Phase 4: snapshot canonical example to anchor the correct sense in
        # the generation prompt (prevents wrong-sense awkward sentences like
        # the استَوَى/dust case). Both fields required — partial example is
        # worse than no example.
        target_example_ar = (lemma.example_ar or "").strip() or None
        target_example_en = (lemma.example_en or "").strip() or None
        from app.services.add_context import add_sentences_for

        target_context_ar = add_sentences_for(db, [lemma_id]).get(lemma_id)

        active_lemmas = (
            db.query(Lemma)
            .join(UserLemmaKnowledge)
            .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(
                ["known", "learning", "lapsed", "acquiring"]
            ))
            .all()
        )
        all_lemmas = (
            db.query(Lemma)
            .join(UserLemmaKnowledge)
            .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(
                ["known", "learning", "lapsed", "acquiring", "encountered"]
            ))
            .all()
        )
        known_words = [
            {"arabic": lem.lemma_ar, "english": lem.gloss_en or "", "lemma_id": lem.lemma_id, "pos": lem.pos or ""}
            for lem in active_lemmas
        ]

        lemma_lookup = build_lemma_lookup(all_lemmas)
        mapping_lookup = build_comprehensive_lemma_lookup(db)

        # Build lemma map for LLM verification (all lemmas by id)
        all_lemma_by_id = {l.lemma_id: l for l in db.query(Lemma).all()}

        content_word_counts = get_content_word_counts(db)
        at_risk_boost = build_at_risk_boost_map(db)
        sample = sample_known_words_weighted(
            known_words, content_word_counts, KNOWN_SAMPLE_SIZE, target_lemma_id=lemma_id,
            at_risk_boost=at_risk_boost,
        )
        avoid_words = get_avoid_words(content_word_counts, known_words)
        diff_params = get_sentence_difficulty_params(db, lemma_id)
    finally:
        db.close()

    # ── Phase 2: LLM generation + validation (no DB lock) ──
    from app.config import settings as _settings
    _log_dir = _settings.log_dir

    clean_target, san_warnings = sanitize_arabic_word(lemma_ar)
    if not clean_target or " " in clean_target or "too_short" in san_warnings:
        logger.warning(f"Skipping generation for uncleanable lemma {lemma_id}: {lemma_ar!r}")
        return 0
    # Prefer the precomputed bare form. strip_diacritics(lemma_ar) drops the
    # implicit ya from defective participles (طَاغٌ → "طاغ") so the validator
    # can't match the correct inflected surface (الطاغي).
    target_bare = lemma_ar_bare or strip_diacritics(clean_target)
    all_bare_forms = set(lemma_lookup.keys())

    # Phase 4: ask Sonnet for at least 5 candidates. Tier A (2026-04-20)
    # measured 2.5x throughput by reordering: validate ALL candidates
    # deterministically first, then rerank only the survivors. The old order
    # (rerank → validate) threw out good sentences on candidates that would
    # fail validation anyway, wasting a Haiku call each time.
    batch_requested = max(5, needed + 2)
    try:
        results = generate_sentences_batch(
            target_word=clean_target,
            target_translation=gloss_en,
            known_words=sample,
            count=batch_requested,
            difficulty_hint=diff_params["difficulty_hint"],
            avoid_words=avoid_words,
            max_words=diff_params["max_words"],
            model_override=model_override,
            target_example_ar=target_example_ar,
            target_example_en=target_example_en,
            target_context_ar=target_context_ar,
            rerank=False,  # deferred to after deterministic validation
        )
    except AllProvidersFailed:
        logger.warning(f"LLM unavailable for sentence generation (lemma {lemma_id})")
        _log_pipeline(_log_dir, {
            "event": "batch_failed", "lemma_id": lemma_id, "target": lemma_ar,
            "model": model_override, "reason": "all_providers_failed",
        })
        return 0

    _log_pipeline(_log_dir, {
        "event": "batch_returned", "lemma_id": lemma_id, "target": lemma_ar,
        "model": model_override, "requested": batch_requested, "returned": len(results),
        "difficulty": diff_params["difficulty_hint"], "known_sample_size": len(sample),
        "had_example": bool(target_example_ar and target_example_en),
        "had_add_sentence": bool(target_context_ar),
    })

    # Phase 2a: Deterministic validation + mapping (no LLM calls)
    from app.services.sentence_validator import batch_verify_sentences

    candidates: list[dict] = []  # sentences that pass deterministic checks
    for res_idx, res in enumerate(results):
        validation = validate_sentence(
            arabic_text=res.arabic,
            target_bare=target_bare,
            known_bare_forms=all_bare_forms,
            known_lemma_lookup=lemma_lookup,
            comprehensive_lemma_lookup=mapping_lookup,
            target_lemma_id=target_lemma_id,
        )
        if not validation.valid:
            _log_pipeline(_log_dir, {
                "event": "validation_failed", "lemma_id": lemma_id, "target": lemma_ar,
                "arabic": res.arabic, "issues": validation.issues,
                "unknown_words": validation.unknown_words,
            })
            continue

        tokens = tokenize_display(res.arabic)
        mappings = map_tokens_to_lemmas(
            tokens=tokens,
            lemma_lookup=mapping_lookup,
            target_lemma_id=target_lemma_id,
            target_bare=target_bare,
        )
        unmapped = [m.surface_form for m in mappings if m.lemma_id is None]
        if unmapped:
            logger.warning(f"Skipping sentence with unmapped words: {unmapped}")
            _log_pipeline(_log_dir, {
                "event": "unmapped_words", "lemma_id": lemma_id, "target": lemma_ar,
                "arabic": res.arabic, "unmapped": unmapped,
            })
            continue

        has_ambiguous = any(m.alternative_lemma_ids for m in mappings)
        candidates.append({
            "arabic": res.arabic,
            "english": res.english,
            "mappings": mappings,
            "has_ambiguous": has_ambiguous,
            "validation": validation,
            "tokens": tokens,
        })

    if not candidates:
        logger.warning(f"No candidates passed deterministic validation for lemma {lemma_id}")
        return 0

    # Phase 2a': Rerank surviving candidates by naturalness (Haiku call).
    # Only rerank when we have more survivors than we need — otherwise keep
    # all survivors (saves a Haiku call when supply ≤ demand).
    rerank_target = max(needed, 2)
    if len(candidates) > rerank_target:
        try:
            from app.services.llm import (
                SentenceResult as _SR,
                rerank_sentences_by_naturalness,
            )
            sr_list = [
                _SR(arabic=c["arabic"], english=c["english"], transliteration="")
                for c in candidates
            ]
            reranked = rerank_sentences_by_naturalness(
                sr_list,
                target_word=clean_target,
                target_translation=gloss_en,
                top_k=rerank_target,
            )
            if reranked:
                # Map reranked SentenceResult.arabic back to candidate dicts.
                good_arabics = [r.arabic for r in reranked]
                cand_by_arabic = {c["arabic"]: c for c in candidates}
                new_cands = [cand_by_arabic[a] for a in good_arabics if a in cand_by_arabic]
                if new_cands:
                    _log_pipeline(_log_dir, {
                        "event": "rerank_kept",
                        "lemma_id": lemma_id, "target": lemma_ar,
                        "before": len(candidates), "after": len(new_cands),
                    })
                    candidates = new_cands
            else:
                # Rerank rejected all — keep candidates unchanged; let
                # verification + gloss gates decide. Log for visibility.
                _log_pipeline(_log_dir, {
                    "event": "rerank_all_bad",
                    "lemma_id": lemma_id, "target": lemma_ar,
                    "candidates": len(candidates),
                })
        except Exception as exc:
            # Fail-open: rerank is a quality filter. Log and continue with
            # unranked candidates so availability isn't regressed. §13.
            _log_pipeline(_log_dir, {
                "event": "rerank_failed",
                "lemma_id": lemma_id, "target": lemma_ar,
                "error": str(exc)[:160],
            })

    # Phase 2b: Batch LLM disambiguation + verification (single CLI call)
    lemma_map_for_verify = {
        lid: all_lemma_by_id[lid]
        for c in candidates
        for m in c["mappings"]
        for lid in [m.lemma_id] + (m.alternative_lemma_ids or [])
        if lid and lid in all_lemma_by_id
    }

    batch_results = batch_verify_sentences(
        candidates,
        lemma_map_for_verify,
        return_invalid_rows=True,
    )
    if batch_results is None:
        logger.warning(f"Batch verification unavailable for lemma {lemma_id}, discarding all")
        return 0

    # Phase 2c: Apply disambiguation + corrections
    valid_sentences: list[dict] = []
    for cand, verify_result in zip(candidates, batch_results):
        if len(valid_sentences) >= needed:
            break
        if verify_result.get("invalid_reason"):
            _log_pipeline(_log_dir, {
                "event": "verification_invalid_row",
                "lemma_id": lemma_id,
                "arabic": cand["arabic"],
                "reason": verify_result["invalid_reason"],
                "positions": verify_result.get("invalid_positions", []),
            })
            continue

        mappings = cand["mappings"]

        # Apply disambiguation choices
        pos_to_mapping = {m.position: m for m in mappings}
        for choice in verify_result.get("disambiguation", []):
            pos = choice.get("position")
            new_lid = choice.get("lemma_id")
            m = pos_to_mapping.get(pos)
            if m and new_lid:
                # Validate the chosen lemma_id is one of the alternatives.
                # Clearing alternatives records that this row's contextual
                # choice was explicit, even when it retained the first ID.
                valid_ids = set([m.lemma_id] + (m.alternative_lemma_ids or []))
                if new_lid in valid_ids:
                    m.lemma_id = new_lid
                    m.alternative_lemma_ids = None

        # Apply corrections
        corrections = verify_result.get("issues", [])
        if corrections:
            correction_db = SessionLocal()
            try:
                failed = apply_corrections(
                    corrections, mappings, correction_db,
                    lemma_lookup=mapping_lookup, arabic_text=cand["arabic"],
                )
                correction_db.commit()
            except Exception:
                correction_db.rollback()
                failed = [True]  # signal failure
            finally:
                correction_db.close()
        else:
            failed = []

        if failed:
            logger.warning(
                f"Mapping correction failed for sentence for lemma {lemma_id}, discarding"
            )
            _log_pipeline(_log_dir, {
                "event": "correction_failed", "lemma_id": lemma_id,
                "arabic": cand["arabic"], "corrections": corrections,
            })
            continue

        if not refresh_target_mapping_flags(
            mappings,
            mapping_lookup,
            {target_bare: target_lemma_id},
            required_target_ids={target_lemma_id},
        ):
            logger.warning(
                "Target mapping changed or disappeared for lemma %s; "
                "discarding sentence",
                lemma_id,
            )
            _log_pipeline(_log_dir, {
                "event": "target_integrity_failed",
                "lemma_id": lemma_id,
                "arabic": cand["arabic"],
            })
            continue

        from app.services.transliteration import transliterate_arabic as _translit_ar

        validation = cand["validation"]
        tokens = cand["tokens"]
        word_count = len(tokens)
        known_count = len(validation.known_words)
        func_count = len(validation.function_words)
        scaffold_pct = round(known_count / max(word_count, 1), 2)

        _log_pipeline(_log_dir, {
            "event": "sentence_accepted", "lemma_id": lemma_id, "target": lemma_ar,
            "arabic": cand["arabic"], "english": cand["english"],
            "word_count": word_count, "known_count": known_count,
            "function_count": func_count, "scaffold_pct": scaffold_pct,
            "had_corrections": len(corrections),
            "had_disambiguation": cand["has_ambiguous"],
        })

        valid_sentences.append({
            "arabic": cand["arabic"],
            "english": cand["english"],
            "transliteration": _translit_ar(cand["arabic"]) or "",
            "mappings": mappings,
        })

    # Gate: reject sentences where any lemma has no gloss
    glossed_sentences = []
    for vs in valid_sentences:
        empty_gloss = [
            m.surface_form for m in vs["mappings"]
            if m.lemma_id and m.lemma_id in all_lemma_by_id
            and not all_lemma_by_id[m.lemma_id].gloss_en
        ]
        if empty_gloss:
            logger.warning(f"Rejecting sentence with glossless lemmas: {empty_gloss}")
            _log_pipeline(_log_dir, {
                "event": "glossless_lemma", "lemma_id": lemma_id,
                "arabic": vs["arabic"], "glossless_words": empty_gloss,
            })
            continue
        glossed_sentences.append(vs)
    valid_sentences = glossed_sentences

    if not valid_sentences:
        _log_pipeline(_log_dir, {
            "event": "batch_zero_valid", "lemma_id": lemma_id, "target": lemma_ar,
            "model": model_override, "returned": len(results),
        })
        return 0

    from app.services.llm import review_sentences_quality

    quality_reviews = review_sentences_quality([
        {"arabic": vs["arabic"], "english": vs["english"]}
        for vs in valid_sentences
    ])
    quality_filtered = []
    for vs, review in zip(valid_sentences, quality_reviews):
        if review.natural and review.translation_correct:
            vs["quality_review"] = review
            quality_filtered.append(vs)
            continue
        _log_pipeline(_log_dir, {
            "event": "quality_rejected",
            "lemma_id": lemma_id,
            "arabic": vs["arabic"],
            "natural": review.natural,
            "translation_correct": review.translation_correct,
            "reason": review.reason[:200],
        })
    valid_sentences = quality_filtered

    if not valid_sentences:
        _log_pipeline(_log_dir, {
            "event": "batch_zero_valid", "lemma_id": lemma_id, "target": lemma_ar,
            "model": model_override, "returned": len(results),
            "reason": "quality_rejected",
        })
        return 0

    # ── Phase 3: DB write (milliseconds) ──
    db = SessionLocal()
    stored = 0
    try:
        for vs in valid_sentences:
            review = vs.get("quality_review")
            reviewed_at = datetime.now(timezone.utc) if review is not None else None
            sent = Sentence(
                arabic_text=vs["arabic"],
                english_translation=vs["english"],
                transliteration=vs["transliteration"],
                source="llm",
                target_lemma_id=target_lemma_id,
                created_at=datetime.now(timezone.utc),
                mappings_verified_at=datetime.now(timezone.utc),
                quality_reviewed_at=reviewed_at,
                quality_natural=bool(review.natural) if review is not None else None,
                quality_translation_correct=bool(review.translation_correct) if review is not None else None,
                quality_reason=review.reason[:500] if review is not None else None,
            )
            db.add(sent)
            db.flush()

            for m in vs["mappings"]:
                sw = SentenceWord(
                    sentence_id=sent.id,
                    position=m.position,
                    surface_form=m.surface_form,
                    lemma_id=m.lemma_id,
                    is_target_word=m.is_target,
                )
                db.add(sw)
            stored += 1

        db.commit()
        logger.info(f"Generated {stored} sentences for lemma {lemma_id}")
    except Exception:
        logger.exception(f"Error writing sentences for lemma {lemma_id}")
        db.rollback()
    finally:
        db.close()
    return stored


BATCH_WORD_SIZE = max(1, int(os.environ.get("ALIF_BATCH_WORD_SIZE", "4")))


def batch_generate_material(
    lemma_ids: list[int],
    count_per_word: int = 2,
    model_override: str = "claude_sonnet",
) -> dict:
    """Generate sentences for multiple words in 2 CLI calls.

    Phase 1: DB read (once for all words)
    Phase 2a: 1 Sonnet call — generate sentences for all words
    Phase 2b: Deterministic validation + mapping
    Phase 2c: 1 Haiku call — batch verify all candidates
    Phase 2d: Apply corrections
    Phase 3: DB write

    Returns: {"generated": N, "words_covered": N, "words_failed": [ids]}
    """
    from app.services.llm import AllProvidersFailed
    from app.services.sentence_validator import (
        apply_corrections,
        batch_verify_sentences,
        build_comprehensive_lemma_lookup,
        build_lemma_lookup,
        map_tokens_to_lemmas,
        refresh_target_mapping_flags,
        sanitize_arabic_word,
        strip_diacritics,
        tokenize_display,
        validate_sentence,
    )
    from app.services.sentence_generator import (
        get_content_word_counts,
        get_avoid_words,
        sample_known_words_weighted,
        build_at_risk_boost_map,
        KNOWN_SAMPLE_SIZE,
    )
    from app.services.transliteration import transliterate_arabic as _translit_ar
    from app.config import settings as _settings

    _log_dir = _settings.log_dir

    # ���─ Phase 1: DB read ──
    db = SessionLocal()
    try:
        attention_excluded = excluded_lemma_ids(db)
        lemma_ids = [lid for lid in lemma_ids if lid not in attention_excluded]
        target_lemmas = (
            db.query(Lemma)
            .filter(Lemma.lemma_id.in_(lemma_ids))
            .all()
        )
        lemma_by_id_target = {l.lemma_id: l for l in target_lemmas}
        from app.services.add_context import add_sentences_for

        add_sentences = add_sentences_for(db, lemma_by_id_target)

        active_lemmas = (
            db.query(Lemma)
            .join(UserLemmaKnowledge)
            .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(
                ["known", "learning", "lapsed", "acquiring"]
            ))
            .all()
        )
        all_lemmas = (
            db.query(Lemma)
            .join(UserLemmaKnowledge)
            .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(
                ["known", "learning", "lapsed", "acquiring", "encountered"]
            ))
            .all()
        )
        known_words = [
            {"arabic": lem.lemma_ar, "english": lem.gloss_en or "", "lemma_id": lem.lemma_id, "pos": lem.pos or ""}
            for lem in active_lemmas
        ]

        lemma_lookup = build_lemma_lookup(all_lemmas)
        mapping_lookup = build_comprehensive_lemma_lookup(db)
        all_lemma_by_id = {l.lemma_id: l for l in db.query(Lemma).all()}

        content_word_counts = get_content_word_counts(db)
        at_risk_boost = build_at_risk_boost_map(db)
        # Sample slightly larger pool since shared across many words
        sample = sample_known_words_weighted(
            known_words, content_word_counts, min(KNOWN_SAMPLE_SIZE + 100, len(known_words)),
            at_risk_boost=at_risk_boost,
        )
        avoid_words = get_avoid_words(content_word_counts, known_words)
    finally:
        db.close()

    # Build target info list — filter uncleanable words
    targets = []  # [{lemma_id, clean_target, target_bare, gloss_en}]
    for lid in lemma_ids:
        lem = lemma_by_id_target.get(lid)
        if not lem:
            continue
        clean, warnings = sanitize_arabic_word(lem.lemma_ar)
        if not clean or "too_short" in warnings or " " in clean:
            logger.warning(f"Batch: skipping uncleanable lemma {lid}: {lem.lemma_ar!r}")
            continue
        targets.append({
            "lemma_id": lid,
            "clean_target": clean,
            "target_bare": strip_diacritics(clean),
            "gloss_en": lem.gloss_en or "",
            "context_ar": add_sentences.get(lid),
        })

    if not targets:
        return {"generated": 0, "words_covered": 0, "words_failed": lemma_ids}

    all_bare_forms = set(lemma_lookup.keys())

    # ── Phase 2a: Sonnet call — generate sentences for all words ──
    #
    # Default: bounded legacy generate-then-validate flow. It writes candidates
    # through one Sonnet call, then relies on deterministic validation,
    # batched mapping verification, and a post-hoc Haiku quality gate.
    #
    # Experimental path (ALIF_USE_LEGACY_BATCH=0): tool-enabled self-correcting
    # Sonnet session. It produced strong benchmark results in 2026-04, but
    # 2026-05 prod logs showed repeated empty structured results.
    if _use_legacy_batch():
        try:
            results = _generate_via_legacy_batch(
                targets=targets,
                sample=sample,
                avoid_words=avoid_words,
                count_per_word=count_per_word,
                model_override=model_override,
                log_dir=_log_dir,
            )
        except (AllProvidersFailed, Exception) as e:
            logger.warning(f"Batch generation failed: {e}")
            return {"generated": 0, "words_covered": 0, "words_failed": [t["lemma_id"] for t in targets]}
    else:
        try:
            results = _generate_via_self_correct(
                targets, count_per_word=count_per_word, log_dir=_log_dir,
            )
        except Exception as e:
            from app.services.llm import mark_claude_cli_unavailable_from_error
            mark_claude_cli_unavailable_from_error(e)
            logger.warning(f"Self-correct batch generation failed: {e}")
            _log_pipeline(_log_dir, {
                "event": "batch_self_correct_failed",
                "target_lemma_ids": [t["lemma_id"] for t in targets],
                "group_size": len(targets),
                "needed_per_target": count_per_word,
                "error": str(e)[:200],
                "legacy_fallback": _allow_legacy_batch_fallback(),
            })
            if not _allow_legacy_batch_fallback():
                return {
                    "generated": 0,
                    "words_covered": 0,
                    "words_failed": [t["lemma_id"] for t in targets],
                }
            _log_pipeline(_log_dir, {
                "event": "batch_self_correct_fallback",
                "target_lemma_ids": [t["lemma_id"] for t in targets],
                "group_size": len(targets),
                "needed_per_target": count_per_word,
                "error": str(e)[:200],
            })
            try:
                results = _generate_via_legacy_batch(
                    targets=targets,
                    sample=sample,
                    avoid_words=avoid_words,
                    count_per_word=count_per_word,
                    model_override=model_override,
                    log_dir=_log_dir,
                )
            except (AllProvidersFailed, Exception) as fallback_exc:
                logger.warning(f"Legacy batch fallback failed: {fallback_exc}")
                return {"generated": 0, "words_covered": 0, "words_failed": [t["lemma_id"] for t in targets]}

    logger.info(
        "Batch generation returned %d sentences for %d words",
        len(results), len(targets),
    )

    # ─�� Phase 2b: Deterministic validation + mapping ──
    candidates = []  # validated sentences ready for LLM verification
    # Track per-word counts to know which words got coverage
    word_candidate_count: dict[int, int] = {t["lemma_id"]: 0 for t in targets}

    for res in results:
        idx = res.target_index
        if idx < 0 or idx >= len(targets):
            continue
        target = targets[idx]
        target_lemma_id = target["lemma_id"]
        target_bare = target["target_bare"]

        # Only keep up to count_per_word valid candidates per word
        if word_candidate_count[target_lemma_id] >= count_per_word:
            continue

        validation = validate_sentence(
            arabic_text=res.arabic,
            target_bare=target_bare,
            known_bare_forms=all_bare_forms,
            known_lemma_lookup=lemma_lookup,
            comprehensive_lemma_lookup=mapping_lookup,
            target_lemma_id=target_lemma_id,
        )
        if not validation.valid:
            _log_pipeline(_log_dir, {
                "event": "batch_validation_failed",
                "lemma_id": target_lemma_id,
                "arabic": res.arabic,
                "issues": validation.issues,
            })
            continue

        tokens = tokenize_display(res.arabic)
        mappings = map_tokens_to_lemmas(
            tokens=tokens,
            lemma_lookup=mapping_lookup,
            target_lemma_id=target_lemma_id,
            target_bare=target_bare,
        )
        unmapped = [m.surface_form for m in mappings if m.lemma_id is None]
        if unmapped:
            continue

        candidates.append({
            "arabic": res.arabic,
            "english": res.english,
            "transliteration": res.transliteration,
            "mappings": mappings,
            "has_ambiguous": any(m.alternative_lemma_ids for m in mappings),
            "validation": validation,
            "tokens": tokens,
            "target_lemma_id": target_lemma_id,
            "target_bare": target_bare,
        })
        word_candidate_count[target_lemma_id] += 1

    if not candidates:
        logger.warning("Batch: no candidates passed deterministic validation")
        return {"generated": 0, "words_covered": 0, "words_failed": [t["lemma_id"] for t in targets]}

    logger.info(
        "Batch: %d/%d sentences passed deterministic validation",
        len(candidates), len(results),
    )

    # ── Phase 2c: Haiku call — batch verify all candidates ──
    lemma_map_for_verify = {
        lid: all_lemma_by_id[lid]
        for c in candidates
        for m in c["mappings"]
        for lid in [m.lemma_id] + (m.alternative_lemma_ids or [])
        if lid and lid in all_lemma_by_id
    }

    batch_results = batch_verify_sentences(
        candidates,
        lemma_map_for_verify,
        return_invalid_rows=True,
    )
    if batch_results is None:
        logger.warning("Batch verification unavailable, discarding all")
        return {"generated": 0, "words_covered": 0, "words_failed": [t["lemma_id"] for t in targets]}

    # ── Phase 2d: Apply corrections ──
    valid_sentences = []  # final sentences ready to store
    for cand, verify_result in zip(candidates, batch_results):
        if verify_result.get("invalid_reason"):
            _log_pipeline(_log_dir, {
                "event": "batch_verification_invalid_row",
                "lemma_id": cand["target_lemma_id"],
                "arabic": cand["arabic"],
                "reason": verify_result["invalid_reason"],
                "positions": verify_result.get("invalid_positions", []),
            })
            continue

        mappings = cand["mappings"]

        # Apply disambiguation choices
        pos_to_mapping = {m.position: m for m in mappings}
        for choice in verify_result.get("disambiguation", []):
            pos = choice.get("position")
            new_lid = choice.get("lemma_id")
            m = pos_to_mapping.get(pos)
            if m and new_lid:
                valid_ids = set([m.lemma_id] + (m.alternative_lemma_ids or []))
                if new_lid in valid_ids:
                    m.lemma_id = new_lid
                    m.alternative_lemma_ids = None

        # Apply corrections
        corrections = verify_result.get("issues", [])
        if corrections:
            correction_db = SessionLocal()
            try:
                failed = apply_corrections(
                    corrections, mappings, correction_db,
                    lemma_lookup=mapping_lookup, arabic_text=cand["arabic"],
                )
                correction_db.commit()
            except Exception:
                correction_db.rollback()
                failed = [True]
            finally:
                correction_db.close()
        else:
            failed = []

        if failed:
            continue

        if not refresh_target_mapping_flags(
            mappings,
            mapping_lookup,
            {cand["target_bare"]: cand["target_lemma_id"]},
            required_target_ids={cand["target_lemma_id"]},
        ):
            _log_pipeline(_log_dir, {
                "event": "batch_target_integrity_failed",
                "lemma_id": cand["target_lemma_id"],
                "arabic": cand["arabic"],
            })
            continue

        # Gloss gate: reject if any lemma has no English gloss
        empty_gloss = [
            m.surface_form for m in mappings
            if m.lemma_id and m.lemma_id in all_lemma_by_id
            and not all_lemma_by_id[m.lemma_id].gloss_en
        ]
        if empty_gloss:
            continue

        valid_sentences.append({
            "arabic": cand["arabic"],
            "english": cand["english"],
            "transliteration": _translit_ar(cand["arabic"]) or cand.get("transliteration", ""),
            "mappings": mappings,
            "target_lemma_id": cand["target_lemma_id"],
        })

    if valid_sentences:
        from app.services.llm import review_sentences_quality

        quality_reviews = review_sentences_quality([
            {"arabic": vs["arabic"], "english": vs["english"]}
            for vs in valid_sentences
        ])
        quality_filtered = []
        for vs, review in zip(valid_sentences, quality_reviews):
            if review.natural and review.translation_correct:
                vs["quality_review"] = review
                quality_filtered.append(vs)
                continue
            _log_pipeline(_log_dir, {
                "event": "batch_quality_rejected",
                "lemma_id": vs["target_lemma_id"],
                "arabic": vs["arabic"],
                "natural": review.natural,
                "translation_correct": review.translation_correct,
                "reason": review.reason[:200],
            })
        valid_sentences = quality_filtered

    if valid_sentences and not _use_legacy_batch():
        for vs in valid_sentences:
            _log_pipeline(_log_dir, {
                "event": "batch_self_correct_accepted",
                "lemma_id": vs["target_lemma_id"],
                "arabic": vs["arabic"],
            })

    # ── Phase 3: DB write ─��
    db = SessionLocal()
    stored = 0
    covered_ids: set[int] = set()
    try:
        for vs in valid_sentences:
            review = vs.get("quality_review")
            reviewed_at = datetime.now(timezone.utc) if review is not None else None
            sent = Sentence(
                arabic_text=vs["arabic"],
                english_translation=vs["english"],
                transliteration=vs["transliteration"],
                source="llm",
                target_lemma_id=vs["target_lemma_id"],
                created_at=datetime.now(timezone.utc),
                mappings_verified_at=datetime.now(timezone.utc),
                quality_reviewed_at=reviewed_at,
                quality_natural=bool(review.natural) if review is not None else None,
                quality_translation_correct=bool(review.translation_correct) if review is not None else None,
                quality_reason=review.reason[:500] if review is not None else None,
            )
            db.add(sent)
            db.flush()

            for m in vs["mappings"]:
                sw = SentenceWord(
                    sentence_id=sent.id,
                    position=m.position,
                    surface_form=m.surface_form,
                    lemma_id=m.lemma_id,
                    is_target_word=m.is_target,
                )
                db.add(sw)

            stored += 1
            covered_ids.add(vs["target_lemma_id"])

        db.commit()
        logger.info(f"Batch: stored {stored} sentences for {len(covered_ids)} words")
    except Exception:
        logger.exception("Error writing batch sentences")
        db.rollback()
    finally:
        db.close()

    all_target_ids = [t["lemma_id"] for t in targets]
    words_failed = [lid for lid in all_target_ids if lid not in covered_ids]

    return {
        "generated": stored,
        "words_covered": len(covered_ids),
        "words_failed": words_failed,
    }


PAIRED_MATERIAL_MAX_PAIRS = 20


def generate_paired_material(lemma_ids: list[int], max_pairs: int = PAIRED_MATERIAL_MAX_PAIRS) -> dict:
    """Generate sentences that each practise two of ``lemma_ids`` together.

    For words entered as one batch (a pre-read): a card that carries two new
    words gives each a review for the price of one card. Only words still in
    acquisition are paired; names are left to their single-target sentences.
    Uses the multi-target generate → validate → write path of the warm cache.

    Returns: {"pairs": N, "generated": N, "words_covered": N}
    """
    from sqlalchemy.orm import joinedload

    from app.services.acquisition_service import PRACTICED_NAME_CATEGORY
    from app.services.attention_policy import maintenance_clause
    from app.services.sentence_generator import (
        build_at_risk_boost_map,
        generate_validated_sentences_multi_target,
        group_words_for_multi_target,
    )
    from app.services.sentence_validator import (
        build_comprehensive_lemma_lookup,
        build_lemma_lookup,
        strip_diacritics,
    )

    stats = {"pairs": 0, "generated": 0, "words_covered": 0}
    if len(lemma_ids) < 2:
        return stats

    db = SessionLocal()
    try:
        lemmas = (
            db.query(Lemma).options(joinedload(Lemma.root))
            .join(UserLemmaKnowledge)
            .filter(
                Lemma.lemma_id.in_(lemma_ids),
                maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring",
                Lemma.gates_completed_at.isnot(None),
                Lemma.word_category.is_(None)
                | Lemma.word_category.notin_(["proper_name", "onomatopoeia", PRACTICED_NAME_CATEGORY]),
            )
            .all()
        )
        word_dicts = [
            {"lemma_id": l.lemma_id, "lemma_ar": l.lemma_ar, "lemma_ar_bare": l.lemma_ar_bare,
             "gloss_en": l.gloss_en or "", "pos": l.pos or "", "root_id": l.root_id}
            for l in lemmas if l.gloss_en
        ]
        groups = group_words_for_multi_target(word_dicts, max_group_size=2)[:max_pairs]
        if not groups:
            return stats
        active_lemmas = (
            db.query(Lemma)
            .join(UserLemmaKnowledge)
            .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(
                ["acquiring", "learning", "known", "lapsed"]
            ))
            .all()
        )
        known_words = [
            {"arabic": l.lemma_ar, "english": l.gloss_en or "", "lemma_id": l.lemma_id, "pos": l.pos or ""}
            for l in active_lemmas
        ]
        lemma_lookup = build_lemma_lookup(active_lemmas)
        mapping_lookup = build_comprehensive_lemma_lookup(db)
        at_risk_boost = build_at_risk_boost_map(db)
    finally:
        db.close()

    stats["pairs"] = len(groups)
    candidates = []
    for group in groups:
        try:
            results = generate_validated_sentences_multi_target(
                target_words=group,
                known_words=known_words,
                count=len(group),
                difficulty_hint="beginner",
                max_words=12,
                lemma_lookup=lemma_lookup,
                at_risk_boost=at_risk_boost,
            )
        except Exception:
            logger.warning("Paired material: generation failed for %s", [w["lemma_id"] for w in group])
            continue
        target_bares = {
            (w.get("lemma_ar_bare") or strip_diacritics(w["lemma_ar"])): w["lemma_id"] for w in group
        }
        candidates.extend((mres, target_bares) for mres in results)
    if not candidates:
        return stats

    db = SessionLocal()
    try:
        validated = validate_multi_target_sentences_batch(db, candidates, mapping_lookup)
    except Exception:
        logger.exception("Paired material: validation failed")
        return stats
    finally:
        db.close()

    covered: set[int] = set()
    db = SessionLocal()
    try:
        for mres, mappings in validated:
            write_multi_target_sentence(db, mres, mappings)
            stats["generated"] += 1
            covered.update(mres.target_lemma_ids)
        db.commit()
    except Exception:
        logger.exception("Paired material: write failed")
        db.rollback()
        return {**stats, "generated": 0}
    finally:
        db.close()
    stats["words_covered"] = len(covered)
    return stats


DUE_MENU_STOCK_TARGET = 60       # unshown sentences carrying >= DUE_MENU_MIN_PRIORITY due words
DUE_MENU_DENSE_MIN = 3           # fewest due words a stored sentence may carry
DUE_MENU_MIN_POOL = 40           # below this many uncovered due words a menu is too thin
DUE_MENU_SIZE = 150
DUE_MENU_SUPPORT_SIZE = 200
DUE_MENU_SENTENCES_PER_CALL = 12
DUE_MENU_MAX_CALLS = 2
DUE_MENU_MIN_PRIORITY = 4
# missed_word_recovery_v1: recently missed due words lead the menu, and enough
# of them without a dense unshown sentence trigger one call even at full stock.
DUE_MENU_MISSED_PER_MENU = 40
DUE_MENU_MISSED_MIN_FOR_EXTRA_CALL = 6


def generate_due_menu_material(
    max_calls: int = DUE_MENU_MAX_CALLS,
    model_override: str | None = None,
    dry_run: bool = False,
) -> dict:
    """Stock sentences that each review several due words at once.

    Ordinary generation serves words that lack a sentence, a few at a time,
    and fills the rest of each sentence with well-known words; about a third
    of the words on a card were due (2026-11-18 analysis). This pass offers
    the model a large menu of FSRS-due words and lets it choose sets that fit
    together. It keeps a stock of unshown dense sentences and stops when the
    stock is full, so its cost follows review activity.

    Written by GPT-6.1 Sol through Codex with Sonnet as fallback (2026-11-18
    model check); ``ALIF_DUE_MENU_WRITER=claude_sonnet`` restores Sonnet.

    Stored through the multi-target verification and write path. The primary
    target is the due word with the fewest reviewable sentences.
    """
    import random

    from app.services.frequency_lanes import due_lane_snapshot
    from app.services.learning_policy import MAX_DUE_WORDS_PER_SENTENCE_CARD
    from app.services.llm import (
        CODEX_FIRST_WRITER,
        generate_sentences_due_menu,
        review_sentences_quality,
    )
    from app.services.sentence_eligibility import reviewable_coverage_counts
    from app.services.sentence_generator import (
        MultiTargetGeneratedSentence,
        _log_quality_review,
    )
    from app.services.sentence_validator import (
        build_comprehensive_lemma_lookup,
        build_lemma_lookup,
        is_function_word_lemma,
        strip_diacritics,
        validate_sentence_multi_target,
    )
    from app.config import settings as _settings

    stats = {
        "stock": 0, "pool": 0, "calls": 0, "returned": 0, "valid": 0,
        "quality_passed": 0, "generated": 0, "due_words_covered": 0,
    }

    db = SessionLocal()
    try:
        snapshot = due_lane_snapshot(db)
        due_ids = set(snapshot.fsrs_due_ids)
        all_due_ids = set(snapshot.due_ids)
        if len(due_ids) < DUE_MENU_MIN_POOL:
            return stats

        # Aliased so the outer SentenceWord does not correlate with the one
        # inside reviewable_sentence_clauses()'s NOT EXISTS subquery.
        sw = aliased(SentenceWord)
        unshown = (
            db.query(sw.sentence_id, sw.lemma_id)
            .join(Sentence, Sentence.id == sw.sentence_id)
            .filter(
                reviewable_sentence_clauses(),
                Sentence.source == "llm",
                func.coalesce(Sentence.times_shown, 0) == 0,
                sw.lemma_id.in_(due_ids),
            )
            .all()
        )
        due_by_sentence: dict[int, set[int]] = {}
        for sentence_id, lemma_id in unshown:
            due_by_sentence.setdefault(sentence_id, set()).add(lemma_id)
        stocked: set[int] = set()
        for lemma_ids in due_by_sentence.values():
            if len(lemma_ids) >= DUE_MENU_MIN_PRIORITY:
                stats["stock"] += 1
                stocked |= lemma_ids
        from app.services.missed_word_recovery import (
            filter_recovery_lane_misses,
            open_misses,
            recovery_order,
        )

        lane_misses = filter_recovery_lane_misses(
            db, open_misses(db, datetime.now(timezone.utc))
        )
        missed_order = [
            lid
            for lid in recovery_order(lane_misses)
            if lid in due_ids and lid not in stocked
        ]
        stats["missed_uncovered"] = len(missed_order)
        missing = DUE_MENU_STOCK_TARGET - stats["stock"]
        if missing <= 0:
            if len(missed_order) < DUE_MENU_MISSED_MIN_FOR_EXTRA_CALL:
                return stats
            missing = DUE_MENU_SENTENCES_PER_CALL

        active_lemmas = (
            db.query(Lemma, UserLemmaKnowledge.knowledge_state)
            .join(UserLemmaKnowledge)
            .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(
                ["acquiring", "learning", "known", "lapsed"]
            ))
            .all()
        )

        def as_word(lemma) -> dict:
            return {"arabic": lemma.lemma_ar, "english": lemma.gloss_en or "",
                    "lemma_id": lemma.lemma_id, "pos": lemma.pos or ""}

        def usable(lemma) -> bool:
            return bool(
                lemma.gloss_en
                and lemma.gates_completed_at is not None
                and lemma.canonical_lemma_id is None
                and lemma.word_category not in ("proper_name", "onomatopoeia", "practiced_name")
                and not is_function_word_lemma(lemma.lemma_ar_bare, lemma.function_word_override)
            )

        main_pool, slow_pool, support_pool = [], [], []
        bare_by_id: dict[int, str] = {}
        for lemma, state in active_lemmas:
            if not usable(lemma):
                continue
            if lemma.lemma_id in due_ids:
                if lemma.lemma_id in stocked:
                    continue
                bare_by_id[lemma.lemma_id] = lemma.lemma_ar_bare or strip_diacritics(lemma.lemma_ar)
                (main_pool if lemma.lemma_id in snapshot.main_due_ids else slow_pool).append(as_word(lemma))
            elif state == "known" and lemma.lemma_id not in all_due_ids:
                support_pool.append(as_word(lemma))
        random.shuffle(main_pool)
        random.shuffle(slow_pool)
        by_id = {w["lemma_id"]: w for w in main_pool + slow_pool}
        missed_pool = [by_id[lid] for lid in missed_order if lid in by_id]
        missed_ids = {w["lemma_id"] for w in missed_pool}
        rest = [w for w in main_pool + slow_pool if w["lemma_id"] not in missed_ids]
        # Each menu opens with its share of missed words, then ordinary due words.
        pool = []
        while missed_pool or rest:
            head = missed_pool[:DUE_MENU_MISSED_PER_MENU]
            missed_pool = missed_pool[DUE_MENU_MISSED_PER_MENU:]
            fill = DUE_MENU_SIZE - len(head)
            pool += head + rest[:fill]
            rest = rest[fill:]
        stats["pool"] = len(pool)
        if len(pool) < DUE_MENU_MIN_POOL:
            return stats

        lemma_lookup = build_lemma_lookup([lemma for lemma, _ in active_lemmas])
        mapping_lookup = build_comprehensive_lemma_lookup(db)
        coverage = reviewable_coverage_counts(db, lemma_ids=due_ids)
    finally:
        db.close()

    known_bare = set(lemma_lookup.keys())
    calls = min(max_calls, -(-missing // DUE_MENU_SENTENCES_PER_CALL), -(-len(pool) // DUE_MENU_SIZE))
    accepted: list[tuple[MultiTargetGeneratedSentence, dict[str, int]]] = []

    for call in range(calls):
        menu = pool[call * DUE_MENU_SIZE:(call + 1) * DUE_MENU_SIZE]
        if len(menu) < DUE_MENU_MIN_POOL:
            break
        support = random.sample(support_pool, min(DUE_MENU_SUPPORT_SIZE, len(support_pool)))
        stats["calls"] += 1
        try:
            results = generate_sentences_due_menu(
                priority_words=menu,
                supporting_words=support,
                count=DUE_MENU_SENTENCES_PER_CALL,
                min_priority=DUE_MENU_MIN_PRIORITY,
                max_priority=MAX_DUE_WORDS_PER_SENTENCE_CARD,
                model_override=(
                    model_override
                    or os.environ.get("ALIF_DUE_MENU_WRITER", "").strip()
                    or CODEX_FIRST_WRITER
                ),
                recently_missed_words=[
                    w for w in menu if w["lemma_id"] in missed_ids
                ] or None,
            )
        except Exception:
            logger.warning("Due menu: generation call %d failed", call + 1, exc_info=True)
            continue
        stats["returned"] += len(results)
        menu_bares = {bare_by_id[w["lemma_id"]]: w["lemma_id"] for w in menu}

        valid: list[tuple[MultiTargetGeneratedSentence, dict[str, int]]] = []
        for res in results:
            validation = validate_sentence_multi_target(
                arabic_text=res.arabic,
                target_bares=menu_bares,
                known_bare_forms=known_bare,
                min_targets=DUE_MENU_DENSE_MIN,
                known_lemma_lookup=lemma_lookup,
            )
            if not validation.valid:
                continue
            found = {bare: menu_bares[bare] for bare, hit in validation.targets_found.items() if hit}
            primary = min(found.values(), key=lambda lid: (coverage.get(lid, 0), lid))
            valid.append((
                MultiTargetGeneratedSentence(
                    arabic=res.arabic,
                    english=res.english,
                    transliteration=res.transliteration,
                    # Only the primary is required to survive mapping
                    # verification; losing one of several due words to a
                    # correction still leaves a useful sentence.
                    target_lemma_ids=[primary],
                    primary_target_lemma_id=primary,
                    target_bares_found=validation.targets_found,
                    attempts=1,
                ),
                found,
            ))
        stats["valid"] += len(valid)
        if not valid:
            continue

        to_review = [{"arabic": m.arabic, "english": m.english} for m, _ in valid]
        try:
            reviews = review_sentences_quality(to_review)
        except Exception:
            logger.warning("Due menu: quality review failed", exc_info=True)
            continue
        _log_quality_review(_settings.log_dir, "due_menu", to_review, reviews)
        for (mres, found), review in zip(valid, reviews):
            if review.natural and review.translation_correct:
                mres.quality_reviewed_at = datetime.now(timezone.utc)
                mres.quality_natural = True
                mres.quality_translation_correct = True
                mres.quality_reason = review.reason[:500]
                accepted.append((mres, found))
    stats["quality_passed"] = len(accepted)

    covered: set[int] = set()
    if accepted:
        db = SessionLocal()
        try:
            validated = validate_multi_target_sentences_batch(db, accepted, mapping_lookup)
        except Exception:
            logger.exception("Due menu: mapping validation failed")
            validated = []
        finally:
            db.close()

        db = SessionLocal()
        try:
            for mres, mappings in validated:
                on_card = {m.lemma_id for m in mappings if m.lemma_id in all_due_ids}
                fsrs_due_on_card = on_card & due_ids
                if (
                    len(fsrs_due_on_card) < DUE_MENU_DENSE_MIN
                    or len(on_card) > MAX_DUE_WORDS_PER_SENTENCE_CARD
                ):
                    continue
                if not dry_run:
                    write_multi_target_sentence(db, mres, mappings)
                stats["generated"] += 1
                covered |= fsrs_due_on_card
            db.commit()
        except Exception:
            logger.exception("Due menu: write failed")
            db.rollback()
            stats["generated"] = 0
            covered = set()
        finally:
            db.close()
    stats["due_words_covered"] = len(covered)
    _log_pipeline(_settings.log_dir, {"event": "due_menu_summary", "dry_run": dry_run, **stats})
    return stats


def validate_multi_target_sentence(
    db,
    result,
    lemma_lookup: dict[str, int],
    target_bares: dict[str, int],
    *,
    trust_palette_mappings: bool = False,
) -> list | None:
    """LLM-only validation phase. No DB writes, no session dirty state.

    Tokenizes + maps, disambiguates homographs, verifies mappings with LLM,
    applies corrections. Returns the validated mappings list with is_target
    pre-computed, or None if the sentence must be discarded.

    ``db`` is used ONLY for read-only Lemma queries. Callers must ensure
    the session has no dirty state when calling — otherwise the query-driven
    autoflush will acquire the SQLite write lock and hold it for the duration
    of the LLM calls (verify ~15-25s, disambig ~5-10s).

    trust_palette_mappings: when True, verifier corrections targeting positions
    flagged is_target=True (i.e. the bare form matches one of the caller's
    target_bares — a verified palette match) are dropped before being passed to
    apply_corrections. The semantics: palette mappings come from a deterministic
    spec (the caller asked the LLM to use lemma[X] for surface Y, and the bare
    confirms the match), not from inference. The verifier's objections at these
    positions are bypassed because we have ground truth. Scaffold-position
    corrections are preserved — the verifier's general gate still applies there.
    Currently used only by root_showcase.py, where same-root crowded sentences
    confuse the verifier into rejecting correctly-mapped palette lemmas.
    """
    from app.services.sentence_validator import (
        map_tokens_to_lemmas,
        refresh_target_mapping_flags,
        tokenize_display,
    )

    tokens = tokenize_display(result.arabic)
    primary_bare = None
    for bare, lid in target_bares.items():
        if lid == result.primary_target_lemma_id:
            primary_bare = bare
            break
    if not primary_bare:
        primary_bare = next(iter(target_bares.keys()), "")

    mappings = map_tokens_to_lemmas(
        tokens=tokens,
        lemma_lookup=lemma_lookup,
        target_lemma_id=result.primary_target_lemma_id,
        target_bare=primary_bare,
    )

    unmapped = [m.surface_form for m in mappings if m.lemma_id is None]
    if unmapped:
        logger.warning(f"Skipping multi-target sentence with unmapped words: {unmapped}")
        return None

    # Disambiguate tokens with multiple candidate lemmas using sentence context
    has_ambiguous = any(m.alternative_lemma_ids for m in mappings)
    if has_ambiguous:
        from app.services.sentence_validator import disambiguate_mappings_llm
        all_ids = set()
        for m in mappings:
            if m.lemma_id:
                all_ids.add(m.lemma_id)
            for a in (m.alternative_lemma_ids or []):
                all_ids.add(a)
        lemma_map_for_disambig = {l.lemma_id: l for l in db.query(Lemma).filter(
            Lemma.lemma_id.in_(list(all_ids))
        ).all()}
        disambig_result = disambiguate_mappings_llm(
            result.arabic, result.english, mappings, lemma_map_for_disambig,
        )
        if disambig_result is None:
            logger.warning("Disambiguation failed for ambiguous multi-target sentence, discarding")
            return None
        mappings = disambig_result

    # Verify mappings — None means verification failed, discard sentence
    from app.services.sentence_validator import (
        apply_corrections,
        verify_and_correct_mappings_llm,
    )
    lemma_map_for_verify = {l.lemma_id: l for l in db.query(Lemma).filter(
        Lemma.lemma_id.in_([m.lemma_id for m in mappings if m.lemma_id])
    ).all()}
    corrections = verify_and_correct_mappings_llm(
        result.arabic, result.english, mappings, lemma_map_for_verify,
    )
    if corrections is None:
        logger.warning("Mapping verification unavailable for multi-target sentence, discarding")
        return None
    if corrections and trust_palette_mappings:
        # Drop corrections at palette positions: the bare form matched a
        # caller-supplied target — that's ground truth, not inference. Leaves
        # scaffold-position corrections intact so apply_corrections's general
        # gate still fires there (and same_lemma rejection on scaffold still
        # works as designed — see apply_corrections docstring).
        palette_positions = {m.position for m in mappings if m.is_target}
        before = len(corrections)
        corrections = [
            c for c in corrections if c.get("position") not in palette_positions
        ]
        dropped = before - len(corrections)
        if dropped:
            logger.info(
                f"trust_palette_mappings: dropped {dropped} verifier "
                f"correction(s) at palette positions for: {result.arabic[:60]}"
            )
    if corrections:
        failed = apply_corrections(
            corrections, mappings, db, arabic_text=result.arabic,
        )
        if failed:
            logger.warning("Mapping correction failed in multi-target sentence, discarding")
            return None

    required_target_ids = set(
        getattr(result, "target_lemma_ids", None)
        or [result.primary_target_lemma_id]
    )
    if not refresh_target_mapping_flags(
        mappings,
        lemma_lookup,
        target_bares,
        required_target_ids=required_target_ids,
    ):
        logger.warning(
            "Required target mapping changed or disappeared in multi-target "
            "sentence, discarding"
        )
        return None

    return mappings


def validate_multi_target_sentences_batch(
    db,
    candidates: list[tuple[object, dict[str, int]]],
    lemma_lookup: dict[str, int],
) -> list[tuple[object, list]]:
    """Validate multi-target generated sentences with batched verifier calls.

    Each candidate is ``(result, target_bares)`` where ``result`` has the same
    shape as ``MultiTargetGeneratedSentence``. Returns validated
    ``(result, mappings)`` pairs ready for ``write_multi_target_sentence``.
    """
    from app.services.sentence_validator import (
        apply_corrections,
        batch_verify_sentences,
        map_tokens_to_lemmas,
        refresh_target_mapping_flags,
        tokenize_display,
    )

    if not candidates:
        return []

    verification_candidates: list[dict] = []
    lemma_ids: set[int] = set()

    for result, target_bares in candidates:
        primary_bare = None
        for bare, lid in target_bares.items():
            if lid == result.primary_target_lemma_id:
                primary_bare = bare
                break
        if not primary_bare:
            primary_bare = next(iter(target_bares.keys()), "")

        tokens = tokenize_display(result.arabic)
        mappings = map_tokens_to_lemmas(
            tokens=tokens,
            lemma_lookup=lemma_lookup,
            target_lemma_id=result.primary_target_lemma_id,
            target_bare=primary_bare,
        )

        unmapped = [m.surface_form for m in mappings if m.lemma_id is None]
        if unmapped:
            logger.warning(f"Skipping multi-target sentence with unmapped words: {unmapped}")
            continue

        for m in mappings:
            if m.lemma_id:
                lemma_ids.add(m.lemma_id)
            for alt_id in m.alternative_lemma_ids or []:
                lemma_ids.add(alt_id)

        verification_candidates.append({
            "result": result,
            "target_bares": target_bares,
            "required_target_ids": set(
                getattr(result, "target_lemma_ids", None)
                or [result.primary_target_lemma_id]
            ),
            "arabic": result.arabic,
            "english": result.english,
            "mappings": mappings,
            "has_ambiguous": any(m.alternative_lemma_ids for m in mappings),
        })

    if not verification_candidates:
        return []

    lemma_map_for_verify = {
        l.lemma_id: l for l in db.query(Lemma).filter(
            Lemma.lemma_id.in_(list(lemma_ids))
        ).all()
    } if lemma_ids else {}

    validated: list[tuple[object, list]] = []
    for i in range(0, len(verification_candidates), MULTI_TARGET_VERIFY_BATCH_SIZE):
        chunk = verification_candidates[i:i + MULTI_TARGET_VERIFY_BATCH_SIZE]
        batch_results = batch_verify_sentences(
            chunk,
            lemma_map_for_verify,
            return_invalid_rows=True,
        )
        if batch_results is None:
            logger.warning("Batch mapping verification unavailable for multi-target sentences")
            continue

        for cand, verify_result in zip(chunk, batch_results):
            if verify_result.get("invalid_reason"):
                logger.warning(
                    "Invalid batch-verifier row for multi-target sentence "
                    "(%s), discarding",
                    verify_result["invalid_reason"],
                )
                continue

            mappings = cand["mappings"]

            pos_to_mapping = {m.position: m for m in mappings}
            for choice in verify_result.get("disambiguation", []):
                pos = choice.get("position")
                new_lid = choice.get("lemma_id")
                m = pos_to_mapping.get(pos)
                if m and new_lid:
                    valid_ids = set([m.lemma_id] + (m.alternative_lemma_ids or []))
                    if new_lid in valid_ids:
                        m.lemma_id = new_lid
                        m.alternative_lemma_ids = None

            corrections = verify_result.get("issues", [])
            if corrections:
                failed = apply_corrections(
                    corrections, mappings, db, arabic_text=cand["result"].arabic,
                )
                if failed:
                    logger.warning("Mapping correction failed in multi-target sentence, discarding")
                    continue

            if not refresh_target_mapping_flags(
                mappings,
                lemma_lookup,
                cand["target_bares"],
                required_target_ids=cand["required_target_ids"],
            ):
                logger.warning(
                    "Required target mapping changed or disappeared in "
                    "multi-target sentence, discarding"
                )
                continue

            validated.append((cand["result"], mappings))

    return validated


def write_multi_target_sentence(
    db,
    result,
    mappings: list,
) -> Sentence:
    """DB-write phase for a validated multi-target sentence. No LLM calls.

    Adds the Sentence + SentenceWord rows. Caller is responsible for commit.
    """
    from app.services.transliteration import transliterate_arabic as _translit_ar
    sent = Sentence(
        arabic_text=result.arabic,
        english_translation=result.english,
        transliteration=_translit_ar(result.arabic) or result.transliteration,
        source="llm",
        target_lemma_id=result.primary_target_lemma_id,
        created_at=datetime.now(timezone.utc),
        mappings_verified_at=datetime.now(timezone.utc),
        quality_reviewed_at=getattr(result, "quality_reviewed_at", None),
        quality_natural=getattr(result, "quality_natural", None),
        quality_translation_correct=getattr(result, "quality_translation_correct", None),
        quality_reason=(
            getattr(result, "quality_reason", None)[:500]
            if getattr(result, "quality_reason", None)
            else None
        ),
    )
    db.add(sent)
    db.flush()

    for m in mappings:
        sw = SentenceWord(
            sentence_id=sent.id,
            position=m.position,
            surface_form=m.surface_form,
            lemma_id=m.lemma_id,
            is_target_word=m.is_target,
        )
        db.add(sw)

    return sent


def generate_word_audio(lemma_id: int) -> None:
    """Background task: generate TTS audio for the word itself."""
    from app.services.tts import (
        DEFAULT_VOICE_ID,
        TTSError,
        TTSKeyMissing,
        audio_generation_enabled,
        cache_key_for,
        generate_and_cache,
        get_cached_path,
    )

    if not audio_generation_enabled():
        logger.info("Word audio generation disabled; skipping lemma %s", lemma_id)
        return

    db = SessionLocal()
    try:
        lemma = db.query(Lemma).filter(Lemma.lemma_id == lemma_id).first()
        if not lemma or lemma.audio_url:
            return

        key = cache_key_for(lemma.lemma_ar, DEFAULT_VOICE_ID)
        if get_cached_path(key):
            lemma.audio_url = f"/api/tts/audio/{key}.mp3"
            db.commit()
            return

        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(
                generate_and_cache(lemma.lemma_ar, DEFAULT_VOICE_ID, cache_key=key)
            )
            lemma.audio_url = f"/api/tts/audio/{key}.mp3"
            db.commit()
        except (TTSError, TTSKeyMissing):
            logger.warning(f"TTS failed for word {lemma_id}")
        finally:
            loop.close()
    except Exception:
        logger.exception(f"Error generating word audio for lemma {lemma_id}")
    finally:
        db.close()


MIN_SENTENCES_PER_WORD = 3
PIPELINE_CAP = 2000  # safety valve only — tier-based lifecycle manages pool size


def rotate_stale_sentences(db, min_shown: int = 1, tier_lookup: dict | None = None) -> int:
    """Retire sentences based on tier lifecycle and scaffold staleness.

    Two retirement paths:
    1. Tier-4 excess: sentences for words not due for 72h+ are retired down to
       their tier floor (0), keeping only never-shown sentences < 24h old.
    2. Scaffold staleness: sentences where all scaffold words are fully known
       (no acquiring words) are retired down to the tier floor.

    The tier floor controls retention: tier 1 keeps ≥2, tier 2 ≥1, tier 3-4 ≥0.
    Returns the number of sentences retired.
    """
    from scripts.rotate_stale_sentences import compute_diversity_score
    from datetime import timedelta

    if tier_lookup is None:
        from app.services.pipeline_tiers import compute_word_tiers, build_tier_lookup
        word_tiers = compute_word_tiers(db)
        tier_lookup = build_tier_lookup(word_tiers)

    sentences = db.query(Sentence).filter(Sentence.is_active == True).all()  # noqa: E712
    all_sw = db.query(SentenceWord).all()
    all_ulk = db.query(UserLemmaKnowledge).all()

    knowledge_map = {k.lemma_id: k for k in all_ulk}
    sw_by_sentence: dict[int, list] = {}
    for sw in all_sw:
        sw_by_sentence.setdefault(sw.sentence_id, []).append(sw)

    active_per_target: dict[int | None, int] = {}
    for s in sentences:
        active_per_target[s.target_lemma_id] = active_per_target.get(s.target_lemma_id, 0) + 1

    now = datetime.utcnow()
    age_cutoff = now - timedelta(hours=24)

    retirable: list[tuple] = []
    for sent in sentences:
        target_id = sent.target_lemma_id
        wt = tier_lookup.get(target_id) if target_id else None
        tier = wt.tier if wt else 4

        # Path 1: Tier-4 excess — retire shown sentences or old never-shown ones
        if tier >= 4 and (sent.times_shown or 0) >= 1:
            retirable.append((sent, 0))  # priority 0 = retire first
            continue
        if tier >= 4 and sent.created_at and sent.created_at < age_cutoff:
            retirable.append((sent, 1))
            continue

        # Path 2: Scaffold staleness — all scaffold words fully known
        sws = sw_by_sentence.get(sent.id, [])
        if not sws:
            continue
        scores = compute_diversity_score(sws, knowledge_map)
        is_stale = (
            scores["acquiring_count"] == 0
            and scores["scaffold_count"] >= 2
            and (sent.times_shown or 0) >= min_shown
        )
        if is_stale:
            retirable.append((sent, 2 if (sent.times_shown or 0) >= 1 else 3))

    retirable.sort(key=lambda x: (x[1], getattr(x[0], 'last_reading_shown_at', None) or datetime.min))

    retire_per_target: dict[int | None, int] = {}
    retired = 0
    for sent, _ in retirable:
        target_id = sent.target_lemma_id
        already_retiring = retire_per_target.get(target_id, 0)
        active = active_per_target.get(target_id, 0)
        wt = tier_lookup.get(target_id) if target_id else None
        # Use tier floor directly — no min_active override
        effective_floor = wt.cap_floor if wt else 0
        if active - already_retiring > effective_floor:
            sent.is_active = False
            retire_per_target[target_id] = already_retiring + 1
            retired += 1

    if retired:
        db.commit()
        logger.info(f"Rotated {retired} sentences (tier lifecycle + staleness)")
        from app.services.activity_log import log_activity
        log_activity(
            db,
            event_type="sentences_retired",
            summary=f"Rotated {retired} sentences (tier lifecycle + staleness)",
            detail={"retired": retired, "total_active": len(sentences)},
        )

    return retired


def warm_sentence_cache(llm_model: str = "claude_sonnet") -> dict:
    """Background task: pre-generate sentences for words likely in the next session.

    Uses a generate-then-write pattern to avoid holding the DB lock during
    LLM calls (which can take 15-30s via Claude CLI). Three phases:
    1. DB read: identify gap words, build lookups, close DB
    2. LLM generation: generate sentences (no DB lock held)
    3. DB write: store results (milliseconds)

    Args:
        llm_model: Model override for sentence generation. Default: claude_sonnet (free via CLI).
    """
    run_id = uuid.uuid4().hex[:8]
    started_at = time.monotonic()
    with db_operation_context(f"warm_sentence_cache run={run_id}"):
        logger.info("Warm cache %s: start model=%s", run_id, llm_model)
        # Prevent concurrent runs from overlapping prefetches — skip if already running
        if not _warm_cache_lock.acquire(blocking=False):
            logger.info("Warm cache %s: skipping, another run already in progress", run_id)
            return {"skipped": True}
        lock_handle = None
        try:
            lock_handle = _try_acquire_material_update_lock()
            if lock_handle is None:
                logger.info(
                    "Warm cache %s: skipping, material update/backfill is already running",
                    run_id,
                )
                return {"skipped": True, "reason": "material_update_active"}
            return _warm_sentence_cache_impl(llm_model, run_id=run_id)
        finally:
            if lock_handle is not None:
                _release_material_update_lock(lock_handle)
            _warm_cache_lock.release()
            logger.info(
                "Warm cache %s: end duration=%.2fs",
                run_id,
                time.monotonic() - started_at,
            )


def _warm_sentence_cache_impl(
    llm_model: str = "claude_sonnet",
    *,
    run_id: str | None = None,
) -> dict:
    from app.services.cohort_service import get_focus_cohort
    from app.services.word_selector import select_next_words
    from app.services.topic_service import ensure_active_topic
    from app.services.sentence_generator import (
        group_words_for_multi_target,
        generate_validated_sentences_multi_target,
        build_at_risk_boost_map,
    )
    from app.services.sentence_validator import (
        build_lemma_lookup,
        build_comprehensive_lemma_lookup,
        strip_diacritics,
    )
    from sqlalchemy import func
    from sqlalchemy.orm import joinedload

    stats = {
        "acquiring_rescue_gaps": 0,
        "form_recovery_gaps": 0,
        "cohort_gaps": 0,
        "intro_gaps": 0,
        "generated": 0,
        "multi_target": 0,
        "rotated": 0,
        "maintenance_passages": 0,
        "mapping_rescue": {},
        "mapping_reverify": {},
    }
    run_label = run_id or "manual"

    # ── Phase 1: DB read ──
    logger.info("Warm cache %s: phase 1 read start", run_label)
    db = SessionLocal()
    try:
        # Compute due-date tiers for tier-aware decisions
        from app.services.pipeline_tiers import compute_word_tiers, build_tier_lookup
        word_tiers = compute_word_tiers(db)
        tier_lookup = build_tier_lookup(word_tiers)

        # Warm cache runs from user-facing review requests. It must not retire
        # active material before proving it can replenish, especially while a
        # cron/backfill job is producing replacements. Tier lifecycle rotation
        # is handled by the locked update_material.py path.
        stats["rotated"] = 0

        # Safety valve only — skip if way over cap. The scheduled material job
        # owns lifecycle rotation.
        total_active = (
            db.query(func.count(Sentence.id))
            .filter(reviewable_sentence_clauses())
            .scalar() or 0
        )
        if total_active >= PIPELINE_CAP:
            logger.warning(f"Warm cache: over reviewable safety cap after rotation ({total_active} >= {PIPELINE_CAP}), skipping")
            return stats

        # Collect all words needing sentences
        gap_word_ids: list[int] = []
        seen_gap_ids: set[int] = set()

        def add_gap_word(lid: int) -> None:
            if lid not in seen_gap_ids:
                gap_word_ids.append(lid)
                seen_gap_ids.add(lid)

        acquiring_rescue_words = acquiring_material_gaps(db, limit=40)
        rescue_rank = {
            w["lemma_id"]: idx for idx, w in enumerate(acquiring_rescue_words)
        }
        for w in acquiring_rescue_words:
            add_gap_word(w["lemma_id"])
        stats["acquiring_rescue_gaps"] = len(acquiring_rescue_words)

        # Token-isolated form recovery uses the ordinary background material
        # pipeline when existing exact-form supply is thin. Session building
        # remains read-only/no-LLM; this phase merely adds the fully vocalized
        # running surface as a bounded generation target.
        from app.services.confusion_service import normalize_surface_form

        recovery_surface_by_id: dict[int, str] = {}
        recovery_rank: dict[int, int] = {}
        recovery_gaps = form_recovery_material_gaps(db, limit=20)
        for gap in recovery_gaps:
            lemma_id = gap["lemma_id"]
            recovery_rank[lemma_id] = len(recovery_rank)
            recovery_surface_by_id[lemma_id] = gap["surface_form"]
            add_gap_word(lemma_id)
        stats["form_recovery_gaps"] = len(recovery_surface_by_id)

        # 1. Focus cohort words below their tier-based sentence target
        cohort = get_focus_cohort(db)
        if cohort:
            sentence_counts = dict(
                db.query(Sentence.target_lemma_id, func.count(Sentence.id))
                .filter(
                    Sentence.target_lemma_id.in_(cohort),
                    reviewable_sentence_clauses(),
                )
                .group_by(Sentence.target_lemma_id)
                .all()
            )
            gaps = []
            for lid in cohort:
                wt = tier_lookup.get(lid)
                target = wt.backfill_target if wt else MIN_SENTENCES_PER_WORD
                if target > 0 and sentence_counts.get(lid, 0) < target:
                    gaps.append(lid)
            stats["cohort_gaps"] = len(gaps)
            for lid in gaps[:20]:
                add_gap_word(lid)

        # 2. Likely auto-introduction candidates (not yet in tier system, use default)
        active_topic = ensure_active_topic(db)
        candidates = select_next_words(db, count=5, domain=active_topic)
        for cand in candidates:
            lid = cand["lemma_id"]
            if lid in seen_gap_ids:
                continue
            count = (
                db.query(func.count(Sentence.id))
                .filter(
                    Sentence.target_lemma_id == lid,
                    reviewable_sentence_clauses(),
                )
                .scalar() or 0
            )
            if count < MIN_SENTENCES_PER_WORD:
                add_gap_word(lid)
                stats["intro_gaps"] = stats.get("intro_gaps", 0) + 1

        # 3. Recency-exhausted words: have enough sentences but ALL shown in last 24h
        from sqlalchemy import or_
        now = datetime.now(timezone.utc)
        recency_cutoff = now - timedelta(days=1)
        recency_exhausted_count = 0
        MAX_RECENCY_EXHAUSTED = 20
        if cohort:
            for lid in cohort:
                if lid in seen_gap_ids:
                    continue
                if recency_exhausted_count >= MAX_RECENCY_EXHAUSTED:
                    break
                active_count = sentence_counts.get(lid, 0)
                wt = tier_lookup.get(lid)
                target = wt.backfill_target if wt else MIN_SENTENCES_PER_WORD
                if active_count < target:
                    continue  # already a gap word, handled above
                fresh_count = (
                    db.query(func.count(Sentence.id))
                    .filter(
                        Sentence.target_lemma_id == lid,
                        reviewable_sentence_clauses(),
                        or_(
                            Sentence.last_reading_shown_at.is_(None),
                            Sentence.last_reading_shown_at < recency_cutoff,
                        ),
                    )
                    .scalar() or 0
                )
                if fresh_count == 0:
                    add_gap_word(lid)
                    recency_exhausted_count += 1
            if recency_exhausted_count:
                stats["recency_exhausted"] = recency_exhausted_count
                logger.info(f"Warm cache: {recency_exhausted_count} recency-exhausted words need fresh sentences")

        # Drop lemmas in generation backoff (chronically-failing words). They'll
        # be re-admitted when the backoff_until timestamp expires. Acquiring
        # rescue is the exception: those words are already in active study, so a
        # missing-material gap must keep trying instead of waiting out backoff.
        backoff_ids = lemmas_on_backoff(db, gap_word_ids)
        if backoff_ids:
            rescue_ids = set(rescue_rank) | set(recovery_rank)
            rescue_backoff_ids = backoff_ids & rescue_ids
            ordinary_backoff_ids = backoff_ids - rescue_backoff_ids
            gap_word_ids = [
                lid for lid in gap_word_ids if lid not in ordinary_backoff_ids
            ]
            if ordinary_backoff_ids:
                stats["backoff_skipped"] = len(ordinary_backoff_ids)
                logger.info(
                    "Warm cache: skipping %d non-rescue words in generation backoff",
                    len(ordinary_backoff_ids),
                )
            if rescue_backoff_ids:
                stats["acquiring_rescue_backoff_overridden"] = len(rescue_backoff_ids)
                logger.info(
                    "Warm cache: overriding generation backoff for %d acquiring rescue gaps",
                    len(rescue_backoff_ids),
                )

        # Sort gap words by tier urgency (most urgent first)
        gap_word_ids.sort(key=lambda lid: (
            0 if lid in recovery_rank else (1 if lid in rescue_rank else 2),
            recovery_rank.get(lid, rescue_rank.get(lid, 1_000_000)),
            tier_lookup[lid].tier if lid in tier_lookup else 4,
            tier_lookup[lid].due_dt or datetime.max.replace(tzinfo=timezone.utc) if lid in tier_lookup else datetime.max.replace(tzinfo=timezone.utc),
        ))

        if not gap_word_ids:
            logger.info("Warm cache %s: no gaps found", run_label)
            return stats

        # Load lemmas for gap words
        gap_lemmas = (
            db.query(Lemma).options(joinedload(Lemma.root))
            .filter(Lemma.lemma_id.in_(gap_word_ids))
            .all()
        )
        lemma_by_id = {l.lemma_id: l for l in gap_lemmas}

        # Build word dicts for multi-target grouping
        word_dicts = []
        for lid in gap_word_ids:
            lem = lemma_by_id.get(lid)
            if lem:
                word_dicts.append({
                    "lemma_id": lid,
                    "lemma_ar": recovery_surface_by_id.get(lid, lem.lemma_ar),
                    "lemma_ar_bare": (
                        normalize_surface_form(recovery_surface_by_id[lid])
                        if lid in recovery_surface_by_id
                        else lem.lemma_ar_bare
                    ),
                    "gloss_en": lem.gloss_en or "",
                    "pos": lem.pos or "",
                    "root_id": lem.root_id,
                })

        # Build known words for LLM prompt
        active_lemmas = (
            db.query(Lemma)
            .join(UserLemmaKnowledge)
            .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(
                ["acquiring", "learning", "known", "lapsed"]
            ))
            .all()
        )
        known_words = [
            {"arabic": l.lemma_ar, "english": l.gloss_en or "", "lemma_id": l.lemma_id, "pos": l.pos or ""}
            for l in active_lemmas
        ]
        lemma_lookup = build_lemma_lookup(active_lemmas)
        mapping_lookup = build_comprehensive_lemma_lookup(db)
        at_risk_boost = build_at_risk_boost_map(db)
        logger.info(
            "Warm cache %s: phase 1 read done gaps=%d known_words=%d at_risk=%d",
            run_label,
            len(gap_word_ids),
            len(known_words),
            len(at_risk_boost),
        )
    except Exception:
        logger.exception("Error in warm_sentence_cache (read phase)")
        return stats
    finally:
        db.close()

    # ── Phase 1.5: Lazy rescue of stale-verified sentences for gap lemmas ─────
    # Cheap LLM verification on existing material before paying to generate
    # new sentences. If rescue closes the gap, drop the lemma from generation.
    logger.info(
        "Warm cache %s: phase 1.5 mapping rescue start gaps=%d",
        run_label,
        len(gap_word_ids),
    )
    try:
        from app.services.mapping_rescue import rescue_sentences_for_lemmas

        rescue_stats = rescue_sentences_for_lemmas(gap_word_ids)
        stats["mapping_rescue"] = rescue_stats.to_dict()
        if rescue_stats.lemmas_now_covered:
            # A generic canonical sentence does not close an exact-form supply
            # gap, so mapping rescue may only remove ordinary gaps here.
            covered = set(rescue_stats.lemmas_now_covered) - set(
                recovery_surface_by_id
            )
            before = len(gap_word_ids)
            gap_word_ids = [lid for lid in gap_word_ids if lid not in covered]
            word_dicts = [wd for wd in word_dicts if wd["lemma_id"] not in covered]
            logger.info(
                "Warm cache: mapping rescue closed %d/%d gap lemmas",
                before - len(gap_word_ids), before,
            )
    except Exception:
        logger.exception("Warm cache: mapping rescue raised; continuing with generation")
    logger.info(
        "Warm cache %s: phase 1.5 mapping rescue done remaining_gaps=%d",
        run_label,
        len(gap_word_ids),
    )

    # ── Phase 1.6: Pre-verify the oldest-stamped active sentences ─────────
    # The one-shot reverify_active_sentences.py sweep brings every active
    # sentence to a fresh verified state at one point in time. This bounded
    # per-warm-pass reverify rolls that over: each call re-checks the oldest
    # ~30 sentences (whose mappings_verified_at is at least 1 day old). The
    # full active corpus rolls over every ~12 days at typical usage.
    logger.info("Warm cache %s: phase 1.6 reverify start", run_label)
    try:
        from app.services.mapping_rescue import reverify_oldest_active_sentences
        reverify_stats = reverify_oldest_active_sentences(max_sentences=30, min_age_days=1)
        stats["mapping_reverify"] = reverify_stats.to_dict()
    except Exception:
        logger.exception("Warm cache: reverify raised; continuing with generation")
    logger.info("Warm cache %s: phase 1.6 reverify done", run_label)

    # If rescue cleared the gap list, the generation phase below no-ops cleanly
    # (empty groups → empty validated → empty writes). Later maintenance and
    # NULL-stamp verification phases still run as designed.

    # ── Phase 2: LLM generation (no DB lock) ──
    groups = group_words_for_multi_target(word_dicts)
    grouped_ids = {
        word["lemma_id"] for group in groups for word in group
    }
    # The generic grouping policy may drop a singleton. Recovery surfaces must
    # still travel through the exact target-bare validator; the ordinary
    # single-word fallback below would silently revert to the citation form.
    recovery_word_by_id = {
        word["lemma_id"]: word
        for word in word_dicts
        if word["lemma_id"] in recovery_surface_by_id
    }
    groups.extend(
        [recovery_word_by_id[lemma_id]]
        for lemma_id in recovery_rank
        if lemma_id not in grouped_ids and lemma_id in recovery_word_by_id
    )
    all_results: list[tuple[list[dict], dict[str, int]]] = []  # (results, target_bares) per group
    logger.info(
        "Warm cache %s: phase 2 multi-target generation start groups=%d",
        run_label,
        len(groups),
    )

    for group in groups:
        try:
            results = generate_validated_sentences_multi_target(
                target_words=group,
                known_words=known_words,
                count=len(group),
                difficulty_hint="beginner",
                max_words=12,
                lemma_lookup=lemma_lookup,
                model_override=llm_model,
                at_risk_boost=at_risk_boost,
            )
            # Defective participles like طَاغٌ store bare="طاغي" (CAMeL includes
            # the implicit ya); strip_diacritics(lemma_ar) drops it and produces
            # "طاغ", which the validator can't match against الطاغي.
            target_bares = {
                (tw.get("lemma_ar_bare") or strip_diacritics(tw["lemma_ar"])): tw["lemma_id"]
                for tw in group
            }
            all_results.append((results, target_bares))
        except Exception:
            logger.warning(f"Warm cache: multi-target failed for group")
    logger.info(
        "Warm cache %s: phase 2 multi-target generation done result_groups=%d",
        run_label,
        len(all_results),
    )

    # ── Phase 3a: Validate multi-target sentences (batched LLM disambig + verify) ──
    # DB reads only — a dedicated session means we never autoflush a write
    # during an LLM call, which was the source of repeated lock contention.
    validated: list[tuple[object, list]] = []
    if all_results:
        logger.info("Warm cache %s: phase 3a validation start", run_label)
        db = SessionLocal()
        try:
            candidates = [
                (mres, target_bares)
                for results, target_bares in all_results
                for mres in results
            ]
            validated = validate_multi_target_sentences_batch(
                db, candidates, mapping_lookup,
            )
        except Exception:
            logger.exception("Warm cache: failed to validate multi-target sentences")
        finally:
            db.close()
        logger.info(
            "Warm cache %s: phase 3a validation done validated=%d",
            run_label,
            len(validated),
        )

    # ── Phase 3b: Write validated sentences (pure DB, milliseconds) ──
    multi_covered: set[int] = set()
    if validated:
        logger.info(
            "Warm cache %s: phase 3b multi-target write start validated=%d",
            run_label,
            len(validated),
        )
        db = SessionLocal()
        try:
            for mres, mappings in validated:
                write_multi_target_sentence(db, mres, mappings)
                stats["generated"] += 1
                stats["multi_target"] += 1
                for lid in mres.target_lemma_ids:
                    multi_covered.add(lid)
            db.commit()
        except Exception:
            logger.warning("Warm cache: failed to write multi-target sentences")
            db.rollback()
            multi_covered.clear()
        finally:
            db.close()
        logger.info(
            "Warm cache %s: phase 3b multi-target write done generated=%d",
            run_label,
            stats["multi_target"],
        )

    # Single-target fallback for any word not actually covered by a written
    # multi-target sentence. This is intentionally after validation/write so a
    # failed group does not consume the only rescue attempt for an acquiring gap.
    single_covered: set[int] = set()
    remaining = [
        lid
        for lid in gap_word_ids
        if lid not in multi_covered and lid not in recovery_surface_by_id
    ]
    logger.info(
        "Warm cache %s: phase 3c single-target fallback start remaining=%d",
        run_label,
        len(remaining),
    )
    for lid in remaining:
        try:
            stored = generate_material_for_word(
                lid, needed=MIN_SENTENCES_PER_WORD, model_override=llm_model
            )
            stats["generated"] += stored
            if stored:
                single_covered.add(lid)
        except Exception:
            logger.warning(f"Warm cache: failed for word {lid}")
    logger.info(
        "Warm cache %s: phase 3c single-target fallback done covered=%d",
        run_label,
        len(single_covered),
    )

    # ── Phase 3d: Update per-lemma generation backoff tracking ──
    # Each lemma in gap_word_ids was an attempt. Success = covered by a
    # multi-target write or a single-target call; failure = no new sentences.
    if gap_word_ids:
        logger.info("Warm cache %s: phase 3d generation outcomes start", run_label)
        db = SessionLocal()
        try:
            covered_all = multi_covered | single_covered
            for lid in gap_word_ids:
                record_generation_result(db, lid, 1 if lid in covered_all else 0)
        except Exception:
            logger.warning("Warm cache: failed to record generation outcomes")
        finally:
            db.close()
        logger.info("Warm cache %s: phase 3d generation outcomes done", run_label)

    # ── Phase 3e: Seed cohesive maintenance passages ───────────────────
    # Runs after normal sentence generation and never blocks session response
    # because warm_sentence_cache is a FastAPI background task. Conservative
    # cap prevents every app open from spending an LLM call.
    try:
        logger.info("Warm cache %s: phase 3e maintenance passage check start", run_label)
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            active_passage_sentence_counts = (
                db.query(
                    Sentence.story_id.label("story_id"),
                    func.count(Sentence.id).label("active_sentence_count"),
                )
                .filter(
                    Sentence.source == "passage",
                    Sentence.is_active.is_(True),
                    Sentence.story_id.isnot(None),
                )
                .group_by(Sentence.story_id)
                .having(func.count(Sentence.id) >= 3)
                .subquery()
            )
            recent_count = (
                db.query(Story)
                .join(
                    active_passage_sentence_counts,
                    active_passage_sentence_counts.c.story_id == Story.id,
                )
                .filter(
                    Story.format_type == "maintenance_passage",
                    Story.status == "active",
                    Story.created_at >= now - MAINTENANCE_PASSAGE_RECENT_WINDOW,
                )
                .count()
            )
            # Supply of due *comfortable* words (stability >= threshold). The
            # per-window passage cap scales with this — more due high-stability
            # words → more passages allowed — rather than a flat count.
            high_stability_due = 0
            for ulk in db.query(UserLemmaKnowledge).filter(
                maintenance_clause(), UserLemmaKnowledge.knowledge_state.in_(["known", "learning", "lapsed"]),
                UserLemmaKnowledge.fsrs_card_json.isnot(None),
            ).all():
                card = parse_json_column(ulk.fsrs_card_json)
                if not isinstance(card, dict):
                    continue
                due_raw = card.get("due")
                stability = card.get("stability")
                if not due_raw or stability is None:
                    continue
                if stability < MAINTENANCE_PASSAGE_MIN_STABILITY_DAYS:
                    continue
                due = datetime.fromisoformat(due_raw)
                if due.tzinfo is None:
                    due = due.replace(tzinfo=timezone.utc)
                if due <= now:
                    high_stability_due += 1
            window_cap = _maintenance_passage_window_cap(high_stability_due)
            from app.services.passage_generator import maintenance_passage_generation_enabled

            should_generate_passage = (
                maintenance_passage_generation_enabled() and recent_count < window_cap
            )
            logger.info(
                "Warm cache %s: phase 3e — %d due comfortable words, window cap %d, "
                "%d generated this window, generate=%s",
                run_label, high_stability_due, window_cap, recent_count,
                should_generate_passage,
            )
        finally:
            db.close()

        if should_generate_passage:
            from app.services.passage_generator import generate_and_store_maintenance_passage

            generation_budget = min(
                MAINTENANCE_PASSAGE_MAX_PER_WARM_RUN,
                max(0, window_cap - recent_count),
            )
            for passage_index in range(generation_budget):
                try:
                    generate_and_store_maintenance_passage(
                        sentence_count=4,
                        model_override=llm_model,
                    )
                    stats["maintenance_passages"] += 1
                except Exception:
                    logger.warning(
                        "Warm cache %s: maintenance passage %d/%d failed",
                        run_label,
                        passage_index + 1,
                        generation_budget,
                        exc_info=True,
                    )
    except Exception:
        logger.warning("Warm cache: maintenance passage generation skipped", exc_info=True)
    logger.info("Warm cache %s: phase 3e maintenance passage check done", run_label)

    # ── Phase 3f: Keep a stock of sentences that review several due words ──
    try:
        stats["due_menu"] = generate_due_menu_material()
        logger.info("Warm cache %s: phase 3f due menu %s", run_label, stats["due_menu"])
    except Exception:
        logger.warning("Warm cache: due-menu generation skipped", exc_info=True)

    # ── Phase 3g: Phrases for open misses whose follow-up will be a phrase ──
    try:
        from app.services.word_fragments import stock_followup_fragments

        stats["followup_fragments"] = stock_followup_fragments()
    except Exception:
        logger.warning("Warm cache: follow-up fragments skipped", exc_info=True)

    # ── Phase 4: Verify unverified active sentences (batch catch-up) ──
    # IMPORTANT: Don't hold DB session during LLM calls — they can hang for minutes
    # and block all other writes (caused "database is locked" cascades).
    MAX_VERIFY_BATCH = 20
    logger.info("Warm cache %s: phase 4 unverified mapping catch-up start", run_label)
    db = SessionLocal()
    try:
        unverified_ids = [
            row[0] for row in db.query(Sentence.id)
            .filter(
                Sentence.is_active == True,
                Sentence.mappings_verified_at.is_(None),
            )
            .limit(MAX_VERIFY_BATCH)
            .all()
        ]
    except Exception:
        logger.warning("Warm cache: verification read phase failed")
        unverified_ids = []
    finally:
        db.close()

    if unverified_ids:
        db = SessionLocal()
        try:
            v_stats = verify_sentence_mappings(db, unverified_ids)
            stats["verified"] = v_stats.get("verified", 0)
            stats["verify_corrected"] = v_stats.get("corrected", 0)
        except Exception:
            logger.warning("Warm cache: verification phase failed")
        finally:
            db.close()
    logger.info(
        "Warm cache %s: phase 4 unverified mapping catch-up done count=%d",
        run_label,
        len(unverified_ids),
    )

    # ── Phase 5: Backfill empty glosses on active lemmas ──
    # Catches any lemmas that slipped through import without English translations.
    # Only processes a small batch per warm-cache run to stay fast.
    from sqlalchemy import or_ as sa_or_
    MAX_GLOSS_BACKFILL = 10
    logger.info("Warm cache %s: phase 5 gloss backfill start", run_label)
    db = SessionLocal()
    try:
        empty_gloss_lemmas = (
            db.query(Lemma)
            .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
            .filter(
                Lemma.canonical_lemma_id.is_(None),
                sa_or_(Lemma.gloss_en.is_(None), Lemma.gloss_en == ""),
                maintenance_clause(),
                UserLemmaKnowledge.knowledge_state.in_(["acquiring", "known", "lapsed", "learning"]),
            )
            .limit(MAX_GLOSS_BACKFILL)
            .all()
        )
        if empty_gloss_lemmas:
            from app.services.llm import generate_completion
            words_for_llm = [
                f"- id={l.lemma_id}, word={l.lemma_ar}, pos={l.pos or 'unknown'}"
                for l in empty_gloss_lemmas
            ]
            prompt = (
                "Translate these Arabic words to concise English dictionary-form glosses.\n"
                "Verbs: infinitive ('to write'). Nouns: singular ('book'). Adj: base ('big').\n\n"
                + "\n".join(words_for_llm)
                + '\n\nReturn JSON array: [{"id": <lemma_id>, "gloss": "english"}]'
            )
            try:
                result = generate_completion(
                    prompt=prompt,
                    system_prompt="Translate Arabic to English. Concise dictionary glosses (1-3 words). JSON only.",
                    json_mode=True,
                    temperature=0.1,
                    task_type="backfill_glosses",
                )
                items = result if isinstance(result, list) else result.get("words", result.get("translations", []))
                lemma_map = {l.lemma_id: l for l in empty_gloss_lemmas}
                filled = 0
                if isinstance(items, list):
                    for item in items:
                        lid = item.get("id")
                        gloss = (item.get("gloss") or item.get("english", "")).strip()
                        if lid and gloss and lid in lemma_map:
                            lemma_map[lid].gloss_en = gloss
                            filled += 1
                    if filled:
                        db.commit()
                stats["glosses_backfilled"] = filled
                logger.info(f"Warm cache Phase 5: backfilled {filled}/{len(empty_gloss_lemmas)} empty glosses")
            except Exception:
                logger.warning("Warm cache: gloss backfill LLM call failed")
    except Exception:
        logger.warning("Warm cache: gloss backfill read phase failed")
    finally:
        db.close()
    logger.info("Warm cache %s: phase 5 gloss backfill done", run_label)

    # ── Phase 6: pipeline watchdog ──
    # Surface any single lemma that burnt >=30 validation failures in 24h
    # with zero acceptances. Caught 2026-05-20: three lemmas accumulated 461
    # failures over a week with no alert.
    try:
        from app.config import settings as _wd_settings
        from app.services.pipeline_watchdog import check_and_alert
        db = SessionLocal()
        try:
            result = check_and_alert(db, _wd_settings.log_dir)
            stats["stuck_lemma_alerts"] = [s.lemma_id for s in result["stuck"]]
            stats["struggling_lemma_alerts"] = [s.lemma_id for s in result["struggling"]]
        finally:
            db.close()
    except Exception:
        logger.exception("Warm cache: pipeline watchdog failed; continuing")

    # ── Phase 7: chimera audit ──
    # DB-wide structural scan for lemmas whose lemma_ar / lemma_ar_bare /
    # forms_json disagree (Form V/VI/VII/VIII/X stem-vs-root, defective
    # participles missing ya, cross-root forms_json). Idempotent
    # ActivityLog emission so the More-tab feed stays clean. Caught
    # 2026-05-21: 8 historical chimeras across the DB.
    try:
        from app.services.chimera_audit import check_and_alert as _ca_check
        db = SessionLocal()
        try:
            cands = _ca_check(db)
            stats["chimera_candidates"] = len(cands)
        finally:
            db.close()
    except Exception:
        logger.exception("Warm cache: chimera audit failed; continuing")

    logger.info("Warm cache %s complete: %s", run_label, stats)
    return stats


def verify_sentence_mappings(db, sentence_ids: list[int]) -> dict:
    """Verify mappings for existing sentences in a single batched LLM call.

    Structured as read → LLM (no DB) → write to avoid holding the SQLite
    write lock during potentially slow LLM calls.

    Returns {"verified": N, "corrected": N, "failed": N}.
    """
    from app.services.llm import generate_completion, AllProvidersFailed

    if not sentence_ids:
        return {"verified": 0, "corrected": 0, "failed": 0}

    # ── Read phase: collect all data into plain dicts ──
    sentences = (
        db.query(Sentence)
        .filter(
            Sentence.id.in_(sentence_ids),
            Sentence.mappings_verified_at.is_(None),
        )
        .all()
    )
    if not sentences:
        return {"verified": 0, "corrected": 0, "failed": 0}

    all_sw = (
        db.query(SentenceWord)
        .filter(SentenceWord.sentence_id.in_([s.id for s in sentences]))
        .order_by(SentenceWord.sentence_id, SentenceWord.position)
        .all()
    )
    sw_by_sentence: dict[int, list] = {}
    for sw in all_sw:
        sw_by_sentence.setdefault(sw.sentence_id, []).append(sw)

    all_lemma_ids = {sw.lemma_id for sw in all_sw if sw.lemma_id}
    lemmas = db.query(Lemma).filter(Lemma.lemma_id.in_(all_lemma_ids)).all() if all_lemma_ids else []
    lemma_by_id = {l.lemma_id: l for l in lemmas}

    stats = {"verified": 0, "corrected": 0, "failed": 0}

    # Build prompt data — track which sentences need LLM vs are trivially OK
    sentence_blocks = []
    # sent_id → idx mapping for LLM results
    sent_id_by_idx: dict[int, int] = {}
    trivially_ok_ids: list[int] = []

    for idx, sent in enumerate(sentences):
        sws = sw_by_sentence.get(sent.id, [])
        if not sws:
            trivially_ok_ids.append(sent.id)
            stats["verified"] += 1
            continue

        word_lines = []
        for sw in sws:
            if sw.lemma_id and sw.lemma_id in lemma_by_id:
                lem = lemma_by_id[sw.lemma_id]
                word_lines.append(
                    f"    {sw.position}: {sw.surface_form} → {lem.lemma_ar} ({lem.gloss_en or '?'})"
                )
        if not word_lines:
            trivially_ok_ids.append(sent.id)
            stats["verified"] += 1
            continue

        sent_id_by_idx[idx] = sent.id
        sentence_blocks.append(
            f"[{idx}] Arabic: {sent.arabic_text}\n"
            f"    English: {sent.english_translation or '?'}\n"
            f"    Mappings:\n" + "\n".join(word_lines)
        )

    # Mark trivially-OK sentences now
    if trivially_ok_ids:
        now = datetime.now(timezone.utc)
        db.query(Sentence).filter(Sentence.id.in_(trivially_ok_ids)).update(
            {Sentence.mappings_verified_at: now}, synchronize_session="fetch"
        )
        try:
            db.commit()
        except Exception:
            db.rollback()

    if not sentence_blocks:
        return stats

    # ── LLM phase: no DB session needed ──
    _batch_verify_schema = {
        "type": "object",
        "properties": {
            "flagged": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "sentence": {"type": "integer"},
                        "position": {"type": "integer"},
                        "surface": {"type": "string"},
                        "current_gloss": {"type": "string"},
                        "correct_lemma_ar": {"type": "string"},
                        "correct_gloss": {"type": "string"},
                        "correct_pos": {"type": "string"},
                    },
                    "required": ["sentence", "position", "correct_lemma_ar", "correct_gloss", "correct_pos"],
                },
            },
        },
        "required": ["flagged"],
    }

    prompt = f"""Check these {len(sentence_blocks)} Arabic sentences for wrong word-lemma mappings.

For each sentence, check if any word's lemma gloss doesn't match what the word means in context.

Flag as WRONG:
- Gloss doesn't match the word's meaning in this sentence
- Homograph collisions: same consonants but different meanings (e.g. احد "Sunday" vs أحد "one/someone")
- A clitic prefix (و/ف/ب/ل/ك) wrongly stripped from a root letter
- Wrong part of speech (noun vs verb homograph)

Do NOT flag:
- Conjugated verbs mapped to dictionary form (when meaning matches)
- Plural/feminine/dual mapped to base lemma
- Possessive suffixes mapped to base noun

When in doubt, flag it — a false positive just causes a retry, but a false negative reaches the user.

Return flagged array: empty if all OK, or one entry per wrong mapping.

Sentences:
{chr(10).join(sentence_blocks)}"""

    system = "You are an Arabic morphology expert. Check mappings against English translations. Flag any mapping where the gloss doesn't fit."
    flagged = None
    for model in ("claude_haiku",):
        try:
            result = generate_completion(
                prompt=prompt,
                system_prompt=system,
                json_schema=_batch_verify_schema,
                temperature=0.0,
                model_override=model,
                timeout=30,
                task_type="mapping_verification_batch",
            )
            flagged = result.get("flagged", [])
            if not isinstance(flagged, list):
                flagged = []
            break
        except (AllProvidersFailed, Exception) as e:
            logger.warning(f"Batch mapping verification failed with {model}: {e}")
            continue

    if flagged is None:
        logger.error("Batch mapping verification failed on ALL models — sentences stay unverified")
        stats["failed"] = len(sent_id_by_idx)
        return stats

    # ── Write phase: apply corrections using fresh DB reads ──
    now = datetime.now(timezone.utc)
    flagged_by_idx: dict[int, list[dict]] = {}
    for flag in flagged:
        if not isinstance(flag, dict) or "sentence" not in flag:
            continue
        sidx = int(flag["sentence"])
        flagged_by_idx.setdefault(sidx, []).append(flag)

    from app.services.sentence_validator import apply_corrections as _apply_corrections
    for idx, sent_id in sent_id_by_idx.items():
        corrections = flagged_by_idx.get(idx)
        if corrections:
            sws = sw_by_sentence.get(sent_id, [])
            failed = _apply_corrections(corrections, sws, db)
            if failed:
                sent_obj = db.query(Sentence).get(sent_id)
                if sent_obj:
                    sent_obj.is_active = False
                logger.info(f"Batch verify: retired sentence {sent_id} — unfixable mapping")
                stats["failed"] += 1
            else:
                stats["corrected"] += 1

    # Mark all checked sentences as verified
    all_checked_ids = list(sent_id_by_idx.values())
    if all_checked_ids:
        db.query(Sentence).filter(Sentence.id.in_(all_checked_ids)).update(
            {Sentence.mappings_verified_at: now}, synchronize_session="fetch"
        )

    stats["verified"] += len(sent_id_by_idx)

    try:
        db.commit()
    except Exception:
        logger.exception("Failed to commit verification results")
        db.rollback()
        stats["failed"] += stats["verified"]
        stats["verified"] = 0

    if stats["corrected"] or stats["failed"]:
        logger.info(f"Batch mapping verification: {stats}")

    return stats


def _generate_audio_for_lemma(db, lemma_id: int) -> None:
    """Generate TTS audio for sentences of a word."""
    from app.services.tts import (
        DEFAULT_VOICE_ID,
        TTSError,
        TTSKeyMissing,
        audio_generation_enabled,
        cache_key_for,
        generate_and_cache,
        get_cached_path,
    )

    if not audio_generation_enabled():
        logger.info("Sentence audio generation disabled; skipping lemma %s", lemma_id)
        return

    sentences = (
        db.query(Sentence)
        .filter(
            Sentence.target_lemma_id == lemma_id,
            Sentence.audio_url.is_(None),
        )
        .all()
    )

    if not sentences:
        return

    loop = asyncio.new_event_loop()
    try:
        for sent in sentences:
            key = cache_key_for(sent.arabic_text, DEFAULT_VOICE_ID)
            if get_cached_path(key):
                sent.audio_url = f"/api/tts/audio/{key}.mp3"
                continue
            try:
                loop.run_until_complete(
                    generate_and_cache(sent.arabic_text, DEFAULT_VOICE_ID, cache_key=key)
                )
                sent.audio_url = f"/api/tts/audio/{key}.mp3"
            except (TTSError, TTSKeyMissing):
                logger.warning(f"TTS failed for sentence {sent.id}")
                continue

        db.commit()
    finally:
        loop.close()


def sentence_shortfall(db, lemma_ids: list[int]) -> dict[int, int]:
    """Words with fewer than MIN_SENTENCES_PER_WORD reviewable sentences, and
    how many each lacks. A sentence counts when the word is its target or one
    of its words (a word practised only as collateral still gets practice)."""
    from sqlalchemy import exists, or_

    from app.models import Sentence, SentenceWord
    from app.services.sentence_eligibility import reviewable_sentence_clauses

    out: dict[int, int] = {}
    for lid in dict.fromkeys(lemma_ids):
        have = (
            db.query(Sentence.id)
            .filter(
                reviewable_sentence_clauses(),
                or_(
                    Sentence.target_lemma_id == lid,
                    exists().where(SentenceWord.sentence_id == Sentence.id, SentenceWord.lemma_id == lid),
                ),
            )
            .limit(MIN_SENTENCES_PER_WORD)
            .count()
        )
        if have < MIN_SENTENCES_PER_WORD:
            out[lid] = MIN_SENTENCES_PER_WORD - have
    return out


def ensure_material(lemma_ids: list[int]) -> dict:
    """Give each word enough reviewable sentences: batches of BATCH_WORD_SIZE
    through the verified batch path when three or more words need them, with a
    single-word fallback for words a batch failed; single-word generation for
    fewer. Shared by the textbook scan, Snap/discover adds and pre-read. Own
    session; the read is closed before any model call."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        needed = sentence_shortfall(db, lemma_ids)
    finally:
        db.close()
    stats = {"checked": len(set(lemma_ids)), "needing": len(needed), "generated": 0, "failed": 0}
    if not needed:
        return stats
    ids = list(needed)
    singles: list[int] = []
    if len(ids) >= 3:
        for i in range(0, len(ids), BATCH_WORD_SIZE):
            chunk = ids[i:i + BATCH_WORD_SIZE]
            try:
                result = batch_generate_material(chunk, count_per_word=MIN_SENTENCES_PER_WORD)
                stats["generated"] += result.get("generated", 0)
                singles.extend(result.get("words_failed", []))
            except Exception:
                logger.exception("material batch failed for %s", chunk)
                singles.extend(chunk)
    else:
        singles = ids
    for lid in singles:
        try:
            stats["generated"] += generate_material_for_word(lid, needed=needed.get(lid, MIN_SENTENCES_PER_WORD))
        except Exception:
            stats["failed"] += 1
            logger.exception("material generation failed for %s", lid)
    logger.info("ensure_material: %s", stats)
    return stats
