"""New word selection algorithm.

Picks optimal words to introduce next based on:
- Frequency core priority — close general-reading gaps first
- Frequency rank (40%) — high-frequency words first
- Root familiarity (30%) — prefer words whose root is partially known
- Pattern coverage (10%) — fill morphological gaps
- Recency buffer (20%) — avoid words too similar to recently introduced ones

Also handles word introduction: creating FSRS cards, tracking root familiarity,
and scheduling initial reinforcement.
"""

import json as _json
import math
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import func, case, or_

from app.services.attention_policy import LEARNER_PICK_SOURCES, admit_learner_pick, excluded_lemma_ids, is_maintained
from app.services.frequent_intake import TEXTBOOK_TARGET_PROGRAMS
from app.models import (
    ReadingTarget,
    FrequencyCoreEntry,
    Root,
    Lemma,
    UserLemmaKnowledge,
    ReviewLog,
    Sentence,
    StoryWord,
    Story,
)
from app.services.grammar_service import grammar_pattern_score
from app.services.transliteration import transliterate_arabic


# Semantic categories that should NOT be introduced together
AVOID_SAME_SESSION = {
    "color", "number", "day", "month", "body_part",
    "family_member", "direction",
}

MAX_NEW_PER_SESSION = 5
DEFAULT_BATCH_SIZE = 3

# --- Source-based priority tiers ---
# Higher tiers ALWAYS beat lower tiers. Within-tier scoring (max ~1.5)
# can never bridge the gap between tiers.
_TIER_BOOK_BASE = 200.0       # Active book words: 200 - page * 2.0
_TIER_BOOK_PAGE_STEP = 2.0    # >1.5 gap ensures strict page ordering
_TIER_READING_RECURRENCE = 260.0  # Repeated need in authentic reading in the last 30 days
_TIER_READING_TARGET = 300.0      # Explicit reading_targets row (novel sprint): always first
_TIER_READING_TARGET_COUNT_STEP = 0.5  # Within the tier, more occurrences in the text go first
_TIER_READING_TARGET_COUNT_MAX = 20
_TIER_READING_TARGET_CHAPTER_STEP = 0.1  # ...and, at equal count, earlier chapters first
_TIER_TEXTBOOK_SCAN = 0.0     # Superseded by _TIER_LEARNER_PICK for textbook_scan
# Learner picks (Snap adds, scanned textbook pages) outrank even open reading
# targets: an explicit learner decision of 2026-11-15. Above the reading-target
# tier's maximum (300 + 20 * 0.5).
_TIER_LEARNER_PICK = 320.0
_TIER_STORY = 10.0            # Active generated/maintenance stories (auto-created)
# An explicitly selected imported story is active reading curriculum, like a
# book_ocr import. Merely being reader-visible (status="active") is not enough:
# stale/private imports with unreviewed mappings previously displaced the real
# frequency curriculum. Selection is explicit via
# metadata_json.curriculum_role="primary".
_TIER_STORY_IMPORTED = 195.0
_SOURCE_TIER_BONUS = {
    "textbook_scan": _TIER_TEXTBOOK_SCAN,
    "duolingo": 6.0,          # Curated beginner curriculum
    "avp_a1": 4.0,            # Expert-validated A1 vocab
    # wiktionary, story_import, others: 0.0 (strictly by frequency)
}
_TOPIC_BONUS_SOURCES = {"textbook_scan", "duolingo"}
_TOPIC_BONUS = 0.3            # Small tiebreaker within OCR/Duolingo
_FREQ_CORE_TOP_500 = 240.0    # Primary general-reading curriculum
_FREQ_CORE_TOP_1000 = 210.0
_FREQ_CORE_TOP_2000 = 170.0
_FREQ_CORE_TOP_5000 = 120.0
# book_frequency_v1: a word in the top book bands outranks every stored-source
# tier, including old textbook-scan backlog. A pick still enters at pick time.
_BOOK_FREQ_TOP_500 = 340.0
_BOOK_FREQ_TOP_1000 = 335.0
_BOOK_FREQ_TOP_2000 = 330.0
# Open targets of a textbook the learner is completing: after the top 1,000 book
# words, before the 1,001-2,000 band.
_TIER_TEXTBOOK_TARGET = 332.0

# Gloss prefixes that indicate Wiktionary reference entries, not real words
_SKIP_GLOSS_PREFIXES = (
    "alternative form of",
    "alternative spelling of",
    "active participle of",
    "passive participle of",
    "accusative plural of",
    "genitive plural of",
    "nominative plural of",
    "accusative singular of",
    "genitive singular of",
    "judeo-arabic spelling of",
    "verbal noun of",
)

# Arabic Unicode block: U+0600–U+06FF, plus supplemental U+0750–U+077F and Arabic Presentation Forms
_NON_ARABIC_RE = re.compile(r"[^\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF\s\u0640]")


def _is_noise_lemma(lemma) -> bool:
    """Return True if this lemma is a Wiktionary reference entry or non-Arabic."""
    gloss = (lemma.gloss_en or "").lower().strip()
    if any(gloss.startswith(prefix) for prefix in _SKIP_GLOSS_PREFIXES):
        return True
    bare = lemma.lemma_ar_bare or ""
    if bare and _NON_ARABIC_RE.search(bare):
        return True
    return False


def _get_recently_failed_roots(db: Session) -> set[int]:
    """Get root_ids that have a sibling which failed (rating=1) in the last 7 days."""
    from app.services.form_recovery_service import is_form_recovery_protected_log

    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    failed_logs = (
        db.query(ReviewLog)
        .filter(
            ReviewLog.rating == 1,
            ReviewLog.reviewed_at >= cutoff,
        )
        .all()
    )
    failed_ids = {
        row.lemma_id
        for row in failed_logs
        if not is_form_recovery_protected_log(row)
    }
    if not failed_ids:
        return set()
    roots = (
        db.query(Lemma.root_id)
        .filter(Lemma.lemma_id.in_(failed_ids), Lemma.root_id.isnot(None))
        .distinct()
        .all()
    )
    return {r[0] for r in roots}


def _resolve_to_canonical(db: Session, lemma_ids: set[int]) -> dict[int, int]:
    """Map variant lemma IDs to their root canonical lemma IDs.

    Follows variant chains (A→B→C) to the root canonical (A→C).
    Returns {variant_id: root_canonical_id} for lemmas that have a canonical form.
    """
    if not lemma_ids:
        return {}
    # Load all canonical mappings in one query
    all_mappings = {
        r.lemma_id: r.canonical_lemma_id
        for r in db.query(Lemma.lemma_id, Lemma.canonical_lemma_id)
        .filter(Lemma.canonical_lemma_id.isnot(None))
        .all()
    }
    result = {}
    for lid in lemma_ids:
        if lid in all_mappings:
            # Follow the chain to the root canonical
            current = all_mappings[lid]
            seen = {lid, current}
            while current in all_mappings:
                nxt = all_mappings[current]
                if nxt in seen:
                    break  # prevent infinite loops
                seen.add(nxt)
                current = nxt
            result[lid] = current
    return result


def _active_story_lemma_ids(db: Session) -> dict[int, dict]:
    """Get lemma_ids of unknown words in active reader stories.

    Resolves variant lemma IDs to their canonical forms so the priority
    bonus reaches the actual introduction candidates. Imported stories receive
    the strong curriculum tier only when explicitly marked
    ``metadata_json.curriculum_role='primary'``; otherwise they retain the weak
    ordinary-story tier while remaining readable.
    """
    rows = (
        db.query(
            StoryWord.lemma_id,
            Story.id,
            Story.title_en,
            Story.title_ar,
            Story.source,
            Story.metadata_json,
        )
        .join(Story, StoryWord.story_id == Story.id)
        .filter(
            Story.status == "active",
            StoryWord.lemma_id.isnot(None),
            StoryWord.is_function_word == False,
            StoryWord.is_known_at_creation == False,
        )
        .all()
    )
    raw_ids = {r[0] for r in rows}
    canon_map = _resolve_to_canonical(db, raw_ids)

    result: dict[int, dict] = {}
    for lemma_id, story_id, title_en, title_ar, source, metadata_json in rows:
        effective_id = canon_map.get(lemma_id, lemma_id)
        metadata = metadata_json
        if isinstance(metadata, str):
            try:
                metadata = _json.loads(metadata)
            except (TypeError, ValueError):
                metadata = {}
        curriculum_role = metadata.get("curriculum_role") if isinstance(metadata, dict) else None
        # Book imports are passive reading material. They must never enter the
        # automatic curriculum merely because the story is active; a lookup in
        # the book reader creates learner state explicitly instead.
        if source == "book_ocr" and not (
            isinstance(metadata, dict) and metadata.get("reader_learning_opt_in") is True
        ):
            continue
        is_primary = source == "imported" and curriculum_role == "primary"

        # Explicit primary membership wins when a word occurs in several active
        # stories. Otherwise preserve the first ordinary membership.
        if effective_id not in result or (
            is_primary and not result[effective_id].get("is_primary_curriculum")
        ):
            result[effective_id] = {
                "title": title_en or title_ar or "Story",
                "story_id": story_id,
                "source": source,
                "curriculum_role": curriculum_role,
                "is_primary_curriculum": is_primary,
            }
    return result


def _book_page_numbers(db: Session) -> dict[int, dict]:
    """Get lemma_id → {page, story_id} for words in active book stories.

    Resolves variant lemma IDs to their canonical forms.
    """
    rows = (
        db.query(StoryWord.lemma_id, StoryWord.page_number, Story.id, Story.metadata_json)
        .join(Story, StoryWord.story_id == Story.id)
        .filter(
            Story.status == "active",
            Story.source == "book_ocr",
            StoryWord.lemma_id.isnot(None),
            StoryWord.page_number.isnot(None),
            StoryWord.is_function_word == False,
        )
        .all()
    )
    def _learning_opted_in(metadata) -> bool:
        if isinstance(metadata, str):
            try:
                metadata = _json.loads(metadata)
            except (TypeError, ValueError):
                return False
        return isinstance(metadata, dict) and metadata.get("reader_learning_opt_in") is True

    rows = [row for row in rows if _learning_opted_in(row[3])]
    raw_ids = {r[0] for r in rows}
    canon_map = _resolve_to_canonical(db, raw_ids)

    result: dict[int, dict] = {}
    for lemma_id, page, story_id, _metadata_json in rows:
        effective_id = canon_map.get(lemma_id, lemma_id)
        if effective_id not in result or page < result[effective_id]["page"]:
            result[effective_id] = {"page": page, "story_id": story_id}
    return result


def _frequency_score(frequency_rank: Optional[int], max_rank: int = 50000) -> float:
    """Higher score for lower (more frequent) rank. Log scale."""
    if frequency_rank is None or frequency_rank <= 0:
        return 0.02  # unknown frequency should not outrank known frequency evidence
    return 1.0 / math.log2(frequency_rank + 2)


def _frequency_core_bonus(core_rank: Optional[int], book_active: bool = False) -> float:
    """Strict priority bonus for the curated high-frequency core."""
    if core_rank is None or core_rank <= 0:
        return 0.0
    if book_active and core_rank <= 2000:
        if core_rank <= 500:
            return _BOOK_FREQ_TOP_500
        return _BOOK_FREQ_TOP_1000 if core_rank <= 1000 else _BOOK_FREQ_TOP_2000
    if core_rank <= 500:
        return _FREQ_CORE_TOP_500
    if core_rank <= 1000:
        return _FREQ_CORE_TOP_1000
    if core_rank <= 2000:
        return _FREQ_CORE_TOP_2000
    if core_rank <= 5000:
        return _FREQ_CORE_TOP_5000
    return 0.0


def _root_familiarity_score(
    db: Session, root_id: Optional[int]
) -> tuple[float, int, int]:
    """Score how familiar the root is. Returns (score, known_count, total_count).

    Highest score when root is partially known (some siblings learned).
    Zero score for completely unknown roots (no siblings known).
    Lower score for fully known roots (all siblings already learned).
    """
    if root_id is None:
        return 0.0, 0, 0

    total = (
        db.query(func.count(Lemma.lemma_id))
        .filter(Lemma.root_id == root_id)
        .scalar() or 0
    )
    if total <= 1:
        return 0.0, 0, total

    known = (
        db.query(func.count(UserLemmaKnowledge.id))
        .join(Lemma)
        .filter(
            Lemma.root_id == root_id,
            UserLemmaKnowledge.knowledge_state.in_(["known", "learning", "acquiring", "lapsed"]),
        )
        .scalar() or 0
    )

    if known == 0:
        return 0.0, 0, total
    if known >= total:
        return 0.1, known, total

    # Peak score when ~30-60% of root family is known
    ratio = known / total
    return ratio * (1.0 - ratio) * 4.0, known, total


def _days_since_introduced(db: Session, root_id: Optional[int]) -> float:
    """Average days since sibling words were introduced. Used for spacing."""
    if root_id is None:
        return 999.0

    latest = (
        db.query(func.max(UserLemmaKnowledge.introduced_at))
        .join(Lemma)
        .filter(Lemma.root_id == root_id)
        .scalar()
    )
    if latest is None:
        return 999.0

    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=timezone.utc)
    delta = datetime.now(timezone.utc) - latest
    return delta.total_seconds() / 86400


def get_root_family(db: Session, root_id: int) -> list[dict]:
    """Get all words from a root with their knowledge state.

    Deduplicates al- prefixed forms when a bare form exists in the same root.
    """
    lemmas = (
        db.query(Lemma)
        .filter(Lemma.root_id == root_id, Lemma.canonical_lemma_id.is_(None))
        .order_by(Lemma.frequency_rank.asc().nullslast())
        .all()
    )
    # Collect bare forms to detect al- duplicates
    bare_forms = {l.lemma_ar_bare for l in lemmas if l.lemma_ar_bare and not l.lemma_ar_bare.startswith("ال")}

    result = []
    for lemma in lemmas:
        bare = lemma.lemma_ar_bare or ""
        # Skip al- form if bare counterpart exists in same root
        if bare.startswith("ال") and bare[2:] in bare_forms:
            continue
        knowledge = lemma.knowledge
        result.append({
            "lemma_id": lemma.lemma_id,
            "lemma_ar": lemma.lemma_ar,
            "lemma_ar_bare": lemma.lemma_ar_bare,
            "gloss_en": lemma.gloss_en,
            "pos": lemma.pos,
            "transliteration": lemma.transliteration_ala_lc,
            "wazn": lemma.wazn,
            "wazn_meaning": lemma.wazn_meaning,
            "state": knowledge.knowledge_state if knowledge else "unknown",
        })
    return result


def _root_familiarity_score_batch(
    root_id: Optional[int],
    root_total_counts: dict[int, int],
    root_known_counts: dict[int, int],
) -> tuple[float, int, int]:
    """Batch version of _root_familiarity_score using pre-fetched counts."""
    if root_id is None:
        return 0.0, 0, 0
    total = root_total_counts.get(root_id, 0)
    if total <= 1:
        return 0.0, 0, total
    known = root_known_counts.get(root_id, 0)
    if known == 0:
        return 0.0, 0, total
    if known >= total:
        return 0.1, known, total
    ratio = known / total
    return ratio * (1.0 - ratio) * 4.0, known, total


def _days_since_introduced_batch(
    root_id: Optional[int],
    root_latest_intro: dict[int, Optional[datetime]],
    now: datetime,
) -> float:
    """Batch version of _days_since_introduced using pre-fetched dates."""
    if root_id is None:
        return 999.0
    latest = root_latest_intro.get(root_id)
    if latest is None:
        return 999.0
    if latest.tzinfo is None:
        latest = latest.replace(tzinfo=timezone.utc)
    return (now - latest).total_seconds() / 86400


def _grammar_pattern_score_batch(
    grammar_features: Optional[list[str]],
    unlocked_set: set[str],
    exposure_map: dict,
) -> float:
    """Batch version of grammar_pattern_score using pre-fetched data."""
    if not grammar_features:
        return 0.1
    from app.services.grammar_service import compute_comfort
    scores = []
    for key in grammar_features:
        if key not in unlocked_set:
            continue
        exp = exposure_map.get(key)
        if exp is None:
            scores.append(1.0)
        else:
            comfort = compute_comfort(exp.times_seen, exp.times_correct, exp.last_seen_at)
            scores.append(max(1.0 - comfort, 0.1))
    if not scores:
        return 0.1
    return sum(scores) / len(scores)


def select_next_words(
    db: Session,
    count: int = DEFAULT_BATCH_SIZE,
    exclude_lemma_ids: Optional[list[int]] = None,
    domain: Optional[str] = None,
) -> list[dict]:
    """Select the best words to introduce next.

    Returns a list of word dicts with scoring breakdown, sorted by score descending.
    """
    exclude = set(exclude_lemma_ids or []) | excluded_lemma_ids(db)

    # Get lemma_ids that are already introduced (have FSRS cards or are acquiring/learning/known)
    # Exclude encountered-only — those ARE candidates
    # Track suspended separately — they can be re-admitted by high-priority sources
    introduced_ids = set()
    encountered_ids = set()
    suspended_ids = set()
    ulk_source_by_id: dict[int, str] = {}
    encountered_query = (
        db.query(
            UserLemmaKnowledge.lemma_id,
            UserLemmaKnowledge.knowledge_state,
            UserLemmaKnowledge.source,
        )
        .all()
    )
    for lid, state, source in encountered_query:
        if source:
            ulk_source_by_id[lid] = source
        if state == "encountered":
            encountered_ids.add(lid)
        elif state == "suspended":
            suspended_ids.add(lid)
        else:
            introduced_ids.add(lid)

    # Candidates: no ULK at all, OR ULK with knowledge_state="encountered"
    # Suspended words are excluded here but re-admitted below if in high-priority sources
    exclude_ids = introduced_ids | suspended_ids
    candidates = (
        db.query(Lemma)
        .filter(
            Lemma.canonical_lemma_id.is_(None),
            Lemma.gates_completed_at.isnot(None),
            # New lexical rows from imported books stay inert until the reader
            # explicitly opts into maintenance. Existing lemmas keep their old source
            # during import and therefore remain eligible on their own merits.
            or_(Lemma.source.is_(None), Lemma.source != "book",
                Lemma.lemma_id.in_(encountered_ids - exclude)),
            Lemma.lemma_id.notin_(exclude_ids) if exclude_ids else True,
            Lemma.lemma_id.notin_(exclude) if exclude else True,
        )
        .all()
    )

    candidates = [c for c in candidates if not _is_noise_lemma(c)]

    from app.services.sentence_validator import is_function_word_lemma
    candidates = [
        c for c in candidates
        if not is_function_word_lemma(
            c.lemma_ar_bare, c.function_word_override
        )
    ]

    story_lemmas = _active_story_lemma_ids(db)
    book_pages = _book_page_numbers(db)

    # Attention exclusions also govern legacy high-priority re-admission.
    suspended_ids -= exclude
    # Re-admit suspended words if they're in active books/stories or from OCR/textbook
    if suspended_ids:
        readmit_ids = set()
        for sid in suspended_ids:
            if sid in book_pages or sid in story_lemmas:
                readmit_ids.add(sid)
        if readmit_ids:
            readmitted = (
                db.query(Lemma)
                .filter(
                    Lemma.lemma_id.in_(readmit_ids),
                    # Variants whose canonical is known/learning were suspended
                    # on 2026-05-06 to prevent dead-end intro attempts (the
                    # `_auto_introduce_words` → `introduce_word` path resolves
                    # them to the already-known canonical and returns
                    # already_known=True, wasting a slot per call). Don't
                    # re-admit them via the book_pages / story_lemmas /
                    # textbook_scan paths above.
                    Lemma.canonical_lemma_id.is_(None),
                )
                .all()
            )
            candidates.extend([
                c for c in readmitted
                if not _is_noise_lemma(c)
                and not is_function_word_lemma(
                    c.lemma_ar_bare, c.function_word_override
                )
            ])
            # Treat readmitted suspended words like encountered for bonus purposes
            encountered_ids.update(c.lemma_id for c in readmitted)

    if not candidates:
        return []

    # Root-sibling interference guard: skip words whose root siblings failed in last 7d
    recently_failed_roots = _get_recently_failed_roots(db)
    if recently_failed_roots:
        candidates = [
            c for c in candidates
            if c.root_id not in recently_failed_roots or c.lemma_id in encountered_ids
        ]

    # --- Batch pre-fetch for scoring ---
    candidate_ids = {c.lemma_id for c in candidates}
    frequency_core_rank_by_id: dict[int, int] = {}
    if candidate_ids:
        frequency_core_rank_by_id = dict(
            db.query(FrequencyCoreEntry.lemma_id, func.min(FrequencyCoreEntry.core_rank))
            .filter(
                FrequencyCoreEntry.lemma_id.in_(candidate_ids),
                FrequencyCoreEntry.excluded_reason.is_(None),
            )
            .group_by(FrequencyCoreEntry.lemma_id)
            .all()
        )

    root_ids = {c.root_id for c in candidates if c.root_id}

    # Root familiarity: total lemma count per root
    root_total_counts = dict(
        db.query(Lemma.root_id, func.count(Lemma.lemma_id))
        .filter(Lemma.root_id.in_(root_ids))
        .group_by(Lemma.root_id)
        .all()
    ) if root_ids else {}

    from app.services import intake_sprint
    sprint = intake_sprint.active(db)
    # Count only proven siblings for the sprint bonus. Legacy root familiarity
    # includes words still being studied.
    sibling_states = ["known"] if sprint else ["known", "learning", "acquiring", "lapsed"]
    # Root familiarity: known lemma count per root
    root_known_counts = dict(
        db.query(Lemma.root_id, func.count(UserLemmaKnowledge.id))
        .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
        .filter(
            Lemma.root_id.in_(root_ids),
            UserLemmaKnowledge.knowledge_state.in_(sibling_states),
        )
        .group_by(Lemma.root_id)
        .all()
    ) if root_ids else {}

    # Recency: latest introduction date per root
    root_latest_intro = dict(
        db.query(Lemma.root_id, func.max(UserLemmaKnowledge.introduced_at))
        .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
        .filter(Lemma.root_id.in_(root_ids))
        .group_by(Lemma.root_id)
        .all()
    ) if root_ids else {}

    now = datetime.now(timezone.utc)
    from app.services.automatic_attention import READING_REASON, modern_frequency_ranks
    from app.services.frequency_lanes import book_frequency_active
    modern_ranks = modern_frequency_ranks(db)
    book_active = book_frequency_active(db)
    reading_recurrence_ids = {
        lid for lid, in db.query(UserLemmaKnowledge.lemma_id).filter(
            UserLemmaKnowledge.attention_disposition == "maintain",
            UserLemmaKnowledge.attention_reason == READING_REASON,
        )
    }
    # Open reading targets (novel sprint): lemma -> (token count in the target
    # text, earliest chapter). A lemma targeted by several programs/chapters
    # keeps its largest count and its earliest chapter.
    reading_target_counts: dict[int, tuple[int, int]] = {}
    textbook_target_lemmas: set[int] = set()
    for lid, text_count, chapter, program in db.query(
        ReadingTarget.lemma_id, ReadingTarget.text_count, ReadingTarget.chapter,
        ReadingTarget.program,
    ).filter(ReadingTarget.retired_at.is_(None)):
        if program in TEXTBOOK_TARGET_PROGRAMS:
            textbook_target_lemmas.add(lid)
        prev = reading_target_counts.get(lid)
        chapter = chapter or 1
        if prev is None:
            reading_target_counts[lid] = (text_count or 1, chapter)
        else:
            reading_target_counts[lid] = (max(prev[0], text_count or 1), min(prev[1], chapter))

    # Grammar: get unlocked features once and batch-fetch exposure records
    from app.services.grammar_service import get_unlocked_features, compute_comfort
    from app.models import GrammarFeature, UserGrammarExposure

    unlocked_info = get_unlocked_features(db)
    unlocked_set = set(unlocked_info["unlocked_features"])

    all_grammar_keys: set[str] = set()
    for c in candidates:
        if c.grammar_features_json:
            feats = c.grammar_features_json
            if isinstance(feats, str):
                feats = _json.loads(feats)
            if isinstance(feats, list):
                all_grammar_keys.update(feats)

    exposure_map: dict[str, UserGrammarExposure] = {}
    if all_grammar_keys:
        rows = (
            db.query(GrammarFeature.feature_key, UserGrammarExposure)
            .join(UserGrammarExposure, UserGrammarExposure.feature_id == GrammarFeature.feature_id)
            .filter(GrammarFeature.feature_key.in_(all_grammar_keys))
            .all()
        )
        for key, exp in rows:
            exposure_map[key] = exp

    scored = []
    for lemma in candidates:
        freq_score = _frequency_score(lemma.frequency_rank)
        root_score, known_siblings, total_siblings = _root_familiarity_score_batch(
            lemma.root_id, root_total_counts, root_known_counts
        )
        days = _days_since_introduced_batch(lemma.root_id, root_latest_intro, now)

        # Slight boost for root family words introduced recently (1-3 days ago)
        # to cluster root family learning, but not on the same day
        recency_bonus = 0.0
        if 1.0 <= days <= 3.0 and root_score > 0:
            recency_bonus = 0.2

        feats = lemma.grammar_features_json
        if isinstance(feats, str):
            feats = _json.loads(feats)
        pattern_score = _grammar_pattern_score_batch(
            feats, unlocked_set, exposure_map
        )

        # --- Priority bonus: strict tier system ---
        # Broad frequency is the default reading prior; actual repeated
        # reading need takes priority below.
        core_rank = frequency_core_rank_by_id.get(lemma.lemma_id)
        # The mixed Quran/fused core remains inventory metadata, not the
        # learner's present-day reading priority.
        core_bonus = _frequency_core_bonus(modern_ranks.get(lemma.lemma_id), book_active)
        priority_source = ulk_source_by_id.get(lemma.lemma_id) or lemma.source
        priority_bonus = _SOURCE_TIER_BONUS.get(priority_source, 0.0)
        priority_tier = priority_source or "other"

        if lemma.lemma_id in story_lemmas:
            story_tier = (
                _TIER_STORY_IMPORTED
                if story_lemmas[lemma.lemma_id].get("is_primary_curriculum")
                else _TIER_STORY
            )
            if story_tier > priority_bonus:
                priority_bonus = story_tier
                priority_tier = "active_story"
        if lemma.lemma_id in book_pages:
            page = book_pages[lemma.lemma_id]["page"]
            book_bonus = _TIER_BOOK_BASE - page * _TIER_BOOK_PAGE_STEP
            if book_bonus > priority_bonus:
                priority_bonus = book_bonus
                priority_tier = f"book_p{page}"
        if core_bonus > priority_bonus:
            priority_bonus = core_bonus
            priority_tier = f"modern_frequency_{modern_ranks[lemma.lemma_id]}"

        if lemma.lemma_id in reading_recurrence_ids:
            priority_bonus = _TIER_READING_RECURRENCE
            priority_tier = "reading_recurrence"

        # An open reading target is explicit learner intent for a specific real
        # text; it outranks every inferred tier. Ties inside the tier follow the
        # word's token frequency in that text (the biggest unlocks first).
        target = reading_target_counts.get(lemma.lemma_id)
        if target is not None:
            target_count, target_chapter = target
            priority_bonus = (
                _TIER_READING_TARGET
                + min(target_count, _TIER_READING_TARGET_COUNT_MAX) * _TIER_READING_TARGET_COUNT_STEP
                - (target_chapter - 1) * _TIER_READING_TARGET_CHAPTER_STEP
            )
            priority_tier = "reading_target"

        if priority_source in LEARNER_PICK_SOURCES:
            priority_bonus = _TIER_LEARNER_PICK
            priority_tier = "learner_pick"

        # book_frequency_v1: the top book bands lead intake. Explicit picks and
        # targets are not lost: they enter learning when the learner makes them.
        if book_active and core_bonus > priority_bonus:
            priority_bonus = core_bonus
            priority_tier = f"book_frequency_{modern_ranks[lemma.lemma_id]}"
        if (
            book_active
            and lemma.lemma_id in textbook_target_lemmas
            and priority_bonus < _TIER_TEXTBOOK_TARGET
        ):
            priority_bonus = _TIER_TEXTBOOK_TARGET
            priority_tier = "textbook_target"

        # Topic as tiebreaker within OCR/Duolingo only
        topic_bonus = 0.0
        if domain and priority_source in _TOPIC_BONUS_SOURCES and lemma.thematic_domain == domain:
            topic_bonus = _TOPIC_BONUS

        # Encountered words (seen in textbook/story but not yet introduced) get a bonus
        encountered_bonus = 0.5 if lemma.lemma_id in encountered_ids else 0.0

        # Proper names and onomatopoeia are strongly deprioritized
        category_penalty = {
            "proper_name": -0.8,
            "onomatopoeia": -1.0,
        }.get(lemma.word_category or "", 0.0)

        total_score = (
            freq_score * 0.4
            + root_score * 0.3
            + recency_bonus * 0.2
            + pattern_score * 0.1
            + priority_bonus
            + topic_bonus
            + encountered_bonus
            + category_penalty
        )

        # Compute forms_translit
        ft = lemma.forms_translit_json
        if not ft and lemma.forms_json:
            ft = {}
            for fk, fv in lemma.forms_json.items():
                if fk in ("gender", "verb_form") or not fv or not isinstance(fv, str):
                    continue
                tr = transliterate_arabic(fv)
                if tr:
                    ft[fk] = tr
            ft = ft or None

        # Pattern examples are deferred to after sort+slice — computing them
        # here cost ~5 SQL queries per scored candidate (subquery for touched
        # roots, joined wazn-match query, then a Root lookup per example) for
        # results that were thrown away when scored[:count] sliced down. See
        # the deferred fill at the bottom of select_next_words.
        pe = []

        scored.append({
            "lemma_id": lemma.lemma_id,
            "lemma_ar": lemma.lemma_ar,
            "lemma_ar_bare": lemma.lemma_ar_bare,
            "gloss_en": lemma.gloss_en,
            "pos": lemma.pos,
            "transliteration": lemma.transliteration_ala_lc,
            "frequency_rank": lemma.frequency_rank,
            "root_id": lemma.root_id,
            "root": lemma.root.root if lemma.root else None,
            "root_meaning": lemma.root.core_meaning_en if lemma.root else None,
            "forms_json": lemma.forms_json,
            "forms_translit": ft,
            "grammar_features": lemma.grammar_features_json or [],
            "audio_url": lemma.audio_url,
            "example_ar": lemma.example_ar,
            "example_en": lemma.example_en,
            "etymology_json": lemma.etymology_json,
            "memory_hooks_json": lemma.memory_hooks_json,
            "word_category": lemma.word_category,
            "function_word_override": lemma.function_word_override,
            "wazn": lemma.wazn,
            "wazn_meaning": lemma.wazn_meaning,
            "frequency_core_rank": core_rank,
            "pattern_examples": pe,
            "story_title": (story_lemmas[lemma.lemma_id]["title"] if lemma.lemma_id in story_lemmas else None),
            "story_id": (
                book_pages[lemma.lemma_id]["story_id"] if lemma.lemma_id in book_pages
                else story_lemmas[lemma.lemma_id]["story_id"] if lemma.lemma_id in story_lemmas
                else None
            ),
            # Deferred — computed only for the top `count` after sort+slice below.
            # Computing it here triggered ~750 get_root_family calls per session
            # (each with N+1 lemma.knowledge lazy loads), costing ~1s for results
            # that were thrown away when scored[:count] sliced down to 15.
            "root_family": [],
            "score": round(total_score, 3),
            "score_breakdown": {
                "frequency": round(freq_score, 3),
                "root_familiarity": round(root_score, 3),
                "recency_bonus": round(recency_bonus, 3),
                "priority_bonus": round(priority_bonus, 3),
                "priority_tier": priority_tier,
                "frequency_core_rank": core_rank,
                "topic_bonus": round(topic_bonus, 3),
                "encountered_bonus": round(encountered_bonus, 3),
                "category_penalty": round(category_penalty, 3),
                "known_siblings": known_siblings,
                "total_siblings": total_siblings,
            },
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    if sprint:
        scored = intake_sprint.prioritize(
            [c for c in scored if c["lemma_id"] not in suspended_ids], modern_ranks, sprint
        )
    top = scored[:count]

    # Deferred heavy fields — computed only for the top `count` after sort+slice.
    # The frontend uses these for the intro card root tree and pattern-example
    # tiles; computing them during scoring was pure waste because scored[:count]
    # threw away results for ~750 candidates.

    # root_family per returned candidate
    for cand in top:
        rid = cand.get("root_id")
        if rid:
            cand["root_family"] = get_root_family(db, rid)

    # pattern_examples: words sharing this candidate's wazn from roots that have
    # any studied lemma. touched_root_ids is the same for every candidate, so
    # we compute it once.
    waznful = [c for c in top if c.get("wazn")]
    if waznful:
        touched_root_ids_sub = (
            db.query(Lemma.root_id)
            .join(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
            .filter(Lemma.root_id.isnot(None))
            .distinct()
            .subquery()
        )
        # Collect every ex_root lookup the loop is going to need, in one query.
        per_cand_examples: dict[int, list[tuple]] = {}
        for cand in waznful:
            examples = (
                db.query(Lemma, UserLemmaKnowledge.knowledge_state)
                .outerjoin(UserLemmaKnowledge, UserLemmaKnowledge.lemma_id == Lemma.lemma_id)
                .filter(
                    Lemma.wazn == cand["wazn"],
                    Lemma.root_id.in_(touched_root_ids_sub),
                    Lemma.lemma_id != cand["lemma_id"],
                    Lemma.canonical_lemma_id.is_(None),
                )
                .order_by(
                    case(
                        (UserLemmaKnowledge.knowledge_state.in_(["known", "learning"]), 0),
                        else_=1,
                    ),
                    Lemma.frequency_rank.asc().nullslast(),
                )
                .limit(4)
                .all()
            )
            per_cand_examples[cand["lemma_id"]] = examples
        # Batch-fetch all referenced ex_root rows in one query
        all_root_ids = {
            ex.root_id for examples in per_cand_examples.values()
            for ex, _ in examples if ex.root_id
        }
        roots_by_id: dict[int, Root] = {}
        if all_root_ids:
            roots_by_id = {
                r.root_id: r for r in
                db.query(Root).filter(Root.root_id.in_(all_root_ids)).all()
            }
        for cand in waznful:
            pe = []
            for ex, ks in per_cand_examples.get(cand["lemma_id"], []):
                ex_root = roots_by_id.get(ex.root_id) if ex.root_id else None
                pe.append({
                    "lemma_id": ex.lemma_id,
                    "lemma_ar": ex.lemma_ar,
                    "gloss_en": ex.gloss_en,
                    "transliteration": ex.transliteration_ala_lc,
                    "root": ex_root.root if ex_root else None,
                    "root_meaning": ex_root.core_meaning_en if ex_root else None,
                    "knowledge_state": ks,
                })
            cand["pattern_examples"] = pe

    return top


def introduce_word(
    db: Session, lemma_id: int, source: str = "study", due_immediately: bool = False,
    enforce_daily_cap: bool = True, learner_pick: bool = False,
) -> dict:
    """Mark a word as introduced, starting acquisition (Leitner 3-box).

    Source values: study (Learn mode), auto_intro (inline review), collocate.
    If due_immediately=True, word is due right now (for auto-intro in current session).
    The daily cap is enforced on learner intake. Internal maintenance callers
    may pass enforce_daily_cap=False, but this never overrides a disposition or
    the reading-support default for a new external import.
    Returns the created knowledge record as dict.
    """
    from app.services.acquisition_service import start_acquisition
    from app.services.canonical_resolution import resolve_canonical_lemma_id

    # Variants must never get their own scheduling rows; redirect to canonical.
    canonical_id = resolve_canonical_lemma_id(db, lemma_id)
    if canonical_id != lemma_id:
        lemma_id = canonical_id

    lemma = db.query(Lemma).filter(Lemma.lemma_id == lemma_id).first()
    if not lemma:
        raise ValueError(f"Lemma {lemma_id} not found")

    existing = (
        db.query(UserLemmaKnowledge)
        .filter(UserLemmaKnowledge.lemma_id == lemma_id)
        .first()
    )
    if existing and not admit_learner_pick(existing, learner_pick):
        return {"lemma_id": lemma_id, "state": existing.knowledge_state,
                "attention_disposition": existing.attention_disposition,
                "cap_deferred": True, "already_known": False, "introduced_at": None}
    if existing:
        if existing.knowledge_state == "suspended":
            from app.services.fsrs_service import reactivate_if_suspended
            reactivate_if_suspended(db, lemma_id, source)
            return {
                "lemma_id": lemma_id,
                "state": "learning",
                "reactivated": True,
            }
        if existing.knowledge_state == "encountered":
            # Transition encountered → acquiring
            ulk = start_acquisition(
                db, lemma_id, source=source, due_immediately=due_immediately,
                enforce_daily_cap=enforce_daily_cap, learner_pick=learner_pick,
            )
            if ulk.knowledge_state != "acquiring":
                db.commit()
                return {
                    "lemma_id": lemma_id,
                    "lemma_ar": lemma.lemma_ar,
                    "gloss_en": lemma.gloss_en,
                    "state": ulk.knowledge_state,
                    "already_known": False,
                    "cap_deferred": True,
                    "introduced_at": None,
                }
            from app.services.topic_service import record_introduction
            record_introduction(db)
            db.commit()
            root_family = []
            if lemma.root_id:
                root_family = get_root_family(db, lemma.root_id)
            return {
                "lemma_id": lemma_id,
                "lemma_ar": lemma.lemma_ar,
                "gloss_en": lemma.gloss_en,
                "state": "acquiring",
                "already_known": False,
                "introduced_at": ulk.introduced_at.isoformat() if ulk.introduced_at else None,
                "root": lemma.root.root if lemma.root else None,
                "root_meaning": lemma.root.core_meaning_en if lemma.root else None,
                "root_family": root_family,
            }
        return {
            "lemma_id": lemma_id,
            "state": existing.knowledge_state,
            "already_known": True,
        }

    # New word — start acquisition
    ulk = start_acquisition(
        db, lemma_id, source=source, due_immediately=due_immediately,
        enforce_daily_cap=enforce_daily_cap, learner_pick=learner_pick,
    )
    if ulk.knowledge_state != "acquiring":
        db.commit()
        return {
            "lemma_id": lemma_id,
            "lemma_ar": lemma.lemma_ar,
            "gloss_en": lemma.gloss_en,
            "state": ulk.knowledge_state,
            "already_known": False,
            "cap_deferred": True,
            "introduced_at": None,
        }
    from app.services.topic_service import record_introduction
    record_introduction(db)
    db.commit()

    root_family = []
    if lemma.root_id:
        root_family = get_root_family(db, lemma.root_id)

    return {
        "lemma_id": lemma_id,
        "lemma_ar": lemma.lemma_ar,
        "gloss_en": lemma.gloss_en,
        "state": "acquiring",
        "already_known": False,
        "introduced_at": ulk.introduced_at.isoformat() if ulk.introduced_at else None,
        "root": lemma.root.root if lemma.root else None,
        "root_meaning": lemma.root.core_meaning_en if lemma.root else None,
        "root_family": root_family,
    }


def get_sentence_difficulty_params(db: Session, lemma_id: int) -> dict:
    """Get sentence generation parameters scaled by word familiarity.

    Newly introduced words get shorter, simpler sentences.
    Well-known words get longer, more complex ones.
    """
    knowledge = (
        db.query(UserLemmaKnowledge)
        .filter(UserLemmaKnowledge.lemma_id == lemma_id)
        .first()
    )

    if not knowledge or not knowledge.introduced_at:
        return {
            "max_words": 7,
            "difficulty_hint": "simple",
            "use_only_top_known": True,
            "description": "Brand new word — short, simple sentence",
        }

    times_seen = knowledge.times_seen or 0
    if knowledge.introduced_at.tzinfo is None:
        introduced = knowledge.introduced_at.replace(tzinfo=timezone.utc)
    else:
        introduced = knowledge.introduced_at
    hours_since = (datetime.now(timezone.utc) - introduced).total_seconds() / 3600

    # Stage 1: First session (< 2 hours, seen < 3 times)
    if hours_since < 2 and times_seen < 3:
        return {
            "max_words": 7,
            "difficulty_hint": "simple",
            "use_only_top_known": True,
            "description": "Initial reinforcement — short and simple",
        }

    # Stage 2: Same day (< 24 hours, seen < 6 times)
    if hours_since < 24 and times_seen < 6:
        return {
            "max_words": 9,
            "difficulty_hint": "simple",
            "use_only_top_known": True,
            "description": "Same-day reinforcement — moderate length",
        }

    # Stage 3: First week (< 168 hours, seen < 10 times)
    if hours_since < 168 and times_seen < 10:
        return {
            "max_words": 11,
            "difficulty_hint": "beginner",
            "use_only_top_known": False,
            "description": "Early consolidation — longer sentences",
        }

    # Stage 4: Established (> 1 week, seen 10+ times)
    return {
        "max_words": 14,
        "difficulty_hint": "intermediate",
        "use_only_top_known": False,
        "description": "Well-known — full natural sentences",
    }
