"""Sentence-centric session assembly.

Selects a review session of sentences that maximally cover due words,
ordered for good learning flow (easy -> hard -> easy).
"""

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, joinedload

from app.services.canonical_resolution import resolve_canonical_via_map
from app.services.fsrs_service import parse_json_column
from app.services.transliteration import transliterate_arabic, transliterate_forms

from app.services.attention_policy import maintenance_clause
from app.models import (
    ConfusionCapture,
    FrequencyCoreEntry,
    GrammarFeature,
    LearnerSettings,
    Lemma,
    ReviewLog,
    Root,
    Sentence,
    SentenceGrammarFeature,
    SentenceReviewLog,
    SentenceWord,
    UserGrammarExposure,
    UserLemmaKnowledge,
)
from app.services.interaction_logger import log_interaction
from app.services.sentence_validator import (
    FUNCTION_WORDS,
    FUNCTION_WORD_GLOSSES,
    _is_function_word,
    is_function_word_lemma,
    build_lemma_lookup,
    normalize_alef,
    strip_diacritics,
    strip_punctuation,
    strip_tatweel,
)
from app.services.frequency_lanes import (
    effective_frequency_ranks,
    frequency_priority_multiplier,
    frequency_priority_sort_key,
    lane_ranks,
    select_slow_lane_sample,
)
from app.services.frequent_intake import interleave_frequent
from app.services.sentence_eligibility import reviewable_sentence_clauses
from app.services.surface_form_experiment import (
    EXACT_SURFACE_MAX_SLOTS_PER_SESSION,
    active_treatment_episodes,
)
from app.services.confusion_service import normalize_surface_form
from app.services.form_recovery_service import (
    form_family,
    open_form_recovery_episodes,
)
from app.services.learning_policy import (
    CONFUSION_CONTEXT_MAX_SLOTS_PER_SESSION,
    CONFUSION_CONTEXT_WINDOW_DAYS,
    MAX_DUE_WORDS_PER_SENTENCE_CARD,
    TRIVIAL_COLLATERAL_RETRIEVABILITY,
    active_daily_intro_cap,
    active_learning_policy_version,
    low_energy_maintenance_enabled,
)

logger = logging.getLogger(__name__)

# Acquisition repetition: how many times an acquiring word should appear in a session.
# Two planned sentence exposures per box preserve encoding/consolidation practice
# without padding sessions. Rating-1 failures are requeued independently and remain
# uncapped, so a failed word is still retried until it succeeds or the session ends.
MIN_ACQUISITION_EXPOSURES = 2  # legacy alias for box 1 / fallback
BOX1_MIN_EXPOSURES = 2
BOX2_MIN_EXPOSURES = 2
MAX_ACQUISITION_EXTRA_SLOTS = 15  # max extra cards beyond session limit for repetitions
FORM_RECOVERY_MAX_SLOTS_PER_SESSION = 1
MAX_AUTO_INTRO_PER_SESSION = 5  # cap new words per single auto-intro call
DAILY_AUTO_INTRO_TARGET = active_daily_intro_cap()
HIGH_ACCURACY_INTRO_BACKLOG_CAP = 200  # allow daily intros while retention is strong
MID_ACCURACY_INTRO_BACKLOG_CAP = 120  # keep daily intros flowing at acceptable accuracy
AUTO_INTRO_ACCURACY_FLOOR = 0.70  # pause introduction if recent accuracy below this
INTRO_RESERVE_FRACTION = 0.3  # fraction of session slots reserved for new word introductions
PIPELINE_BACKLOG_THRESHOLD = 80  # suppress reserved intros only when backlog is genuinely high
LOW_TIER_INTRO_SOURCES = {"wiktionary", "story_import", "manual", "flag_autocreate", "other"}
LOW_TIER_BLOCK_BACKLOG = 60  # block low-tier auto-intros once box-1 acquiring exceeds this
SESSION_SCAFFOLD_DECAY = 0.5  # per-appearance decay for scaffold words already in session
JACCARD_VETO_THRESHOLD = 0.7  # max lemma-set Jaccard between two sentences in same session
TEXT_VETO_RATIO = 0.86  # max normalized Arabic char similarity in same session
TEXT_TOKEN_VETO_THRESHOLD = 0.8  # max normalized Arabic token Jaccard in same session
NEVER_REVIEWED_BOOST = 5.0  # score multiplier for sentences targeting acquiring words with 0 reviews
LAPSED_BOOST = 3.0  # score multiplier for sentences targeting lapsed words (re-expose soon)
PREREAD_BOOST = 3.0  # score multiplier for sentences covering words from a recent pre-read batch
OVERDUE_ESCALATION_DAYS = 0.5  # start escalating as soon as a card is past due
OVERDUE_ESCALATION_MAX = 6.0  # max multiplier for severely overdue words
MAX_UNKNOWN_SCAFFOLD = 2  # max unknown non-target words per sentence (prevents overwhelming density)
MIN_SESSION_SENTENCES = 5  # minimum sentences before pulling in almost-due words
COMPREHENSIBILITY_THRESHOLD = 0.6  # min fraction of scaffold words that must be known
OLDEST_DUE_FIRST_BLOCK = 5  # first cards should shrink aged debt before normal set cover
SELECTOR_POLICY_S0 = "s0"
SELECTOR_POLICY_S1 = "s1_filled_opening"
SELECTOR_POLICY_S1B = "s1b_coverage_budgeted"
SELECTOR_POLICY_RECOVERY = "r1_established_lapse"
SELECTOR_POLICIES = {
    SELECTOR_POLICY_S0,
    SELECTOR_POLICY_S1,
    SELECTOR_POLICY_S1B,
    SELECTOR_POLICY_RECOVERY,
}
S1B_BASE_OPENING_CARDS = 2
S1B_MAX_OPENING_CARDS = 3
S1B_MAX_MARGINAL_COVERAGE_LOSS = 0
ESTABLISHED_LAPSE_MIN_PRE_STABILITY_DAYS = 7.0
PASSAGE_MIN_SENTENCES = 3
PASSAGE_MAX_SENTENCES = 5
PASSAGE_MIN_DUE_WORDS = 3
PASSAGE_PREFERRED_DUE_WORDS = 4
PASSAGE_REVIEW_STATES = {"known", "learning", "lapsed"}
PASSAGE_MAX_CARDS_PER_SESSION = 2
# Temporarily keep maintenance passages out of the sentence-review queue. The
# generation, grouping, rendering, and review-credit paths remain intact so the
# format can be re-enabled without migrating or rewriting stored stories.
MAINTENANCE_PASSAGE_REVIEW_ENABLED = False
LLM_UNREVIEWED_QUALITY_MULTIPLIER = 0.55


def _sentence_review_queue_source_clause():
    """SQL clause for sources currently admitted to sentence review."""
    if MAINTENANCE_PASSAGE_REVIEW_ENABLED:
        return True
    return or_(Sentence.source.is_(None), Sentence.source != "passage")


def _source_bonus_for_sentence(sent: Sentence) -> float:
    if sent.source == "passage":
        return 2.0
    # Root-showcase sentences earn a boost so they actually surface — without
    # one they compete on equal footing with regular LLM sentences for their
    # primary target and a small showcase library (~30 sentences) would
    # otherwise appear roughly never. 1.8 sits below 'passage' (the strongest
    # collateral-credit card we have) but well above book/corpus.
    if getattr(sent, "kind", None) == "root_showcase":
        return 1.8
    if sent.source in ("book", "corpus"):
        return 1.3
    return 1.0


def _never_understood_in_mode_clause(mode: str):
    """Exclude sentences that have ever received Know All in this mode.

    The denormalized `last_*_comprehension` columns drive short retry timing,
    but cannot express "ever understood" if a stale client later writes a
    partial result. The review log is the durable evidence for this one-and-done
    rule. Legacy NULL review modes are reading reviews.
    """
    if mode == "listening":
        mode_clause = SentenceReviewLog.review_mode == "listening"
    else:
        mode_clause = or_(
            SentenceReviewLog.review_mode == "reading",
            SentenceReviewLog.review_mode.is_(None),
        )
    return ~Sentence.review_logs.any(
        (SentenceReviewLog.comprehension == "understood") & mode_clause
    )


def _book_sentence_blocked_for_acquiring(sent: Sentence, word_metas: list) -> bool:
    """Authentic book/corpus sentences must never PRACTICE acquiring-state words.

    Durable user rule (2026-05-26, stated repeatedly): authentic sentences are
    written for fluent readers; a Box-1/2/3 word needs LLM-scaffolded material
    (warm_sentence_cache's job). Book/corpus sentences may serve a word only
    once it has graduated to an FSRS card (learning/known/lapsed). The gate
    applies to the sentence's DUE (practiced) words — collateral scaffold
    appearances are governed by the comprehensibility gate instead.
    """
    if sent.source not in ("book", "corpus"):
        return False
    return any(w.is_due and w.knowledge_state == "acquiring" for w in word_metas)


def _quality_multiplier_for_sentence(sent: Sentence) -> float:
    """Prefer quality-reviewed LLM rows, but keep unreviewed rows as fallback.

    Short sentences are not penalized here. The quality distinction is about
    semantic plausibility and translation correctness, not word count.
    """
    source = getattr(sent, "source", None)
    natural = getattr(sent, "quality_natural", None)
    translation_correct = getattr(sent, "quality_translation_correct", None)

    # Authentic rows historically had no persisted QA, so NULL remains
    # neutral. Once book/corpus QA has completed, though, a failed verdict is a
    # hard block just like a failed generated sentence. This mirrors the
    # central reviewability defense in sentence_eligibility.
    if source in ("book", "corpus"):
        if getattr(sent, "quality_reviewed_at", None) is not None:
            return (
                1.0
                if natural is True and translation_correct is True
                else 0.0
            )
        return 1.0
    if source != "llm":
        return 1.0

    if natural is False or translation_correct is False:
        return 0.0
    if natural is True and translation_correct is True:
        return 1.0
    if getattr(sent, "quality_reviewed_at", None) is not None:
        return 1.0
    return LLM_UNREVIEWED_QUALITY_MULTIPLIER


def _intro_slots_for_accuracy(accuracy: float) -> int:
    """Return how many words to auto-introduce based on recent session accuracy.

    Replaces the binary pause/continue logic with a graduated ramp:
    - <70%: 0 (struggling, don't add new words)
    - 70-85%: 3 (doing okay, slow introduction)
    - >=85%: MAX_AUTO_INTRO_PER_SESSION (doing well, full speed)
    """
    if accuracy < 0.70:
        return 0
    if accuracy < 0.85:
        return 3
    return MAX_AUTO_INTRO_PER_SESSION


def _get_accuracy_intro_slots(db: Session, now: datetime) -> int:
    """Compute how many intro slots the learner's accuracy allows."""
    recent_reviews = (
        db.query(ReviewLog)
        .filter(ReviewLog.reviewed_at >= (now - timedelta(days=2)).replace(tzinfo=None))
        .all()
    )
    if len(recent_reviews) >= 10:
        correct = sum(1 for r in recent_reviews if r.rating >= 3)
        accuracy = correct / len(recent_reviews)
        return _intro_slots_for_accuracy(accuracy)
    return 4  # conservative default with insufficient data


def _intro_backlog_threshold_for_accuracy(recent_accuracy: float) -> int:
    """Return acquiring-backlog cap for reserved new-word slots."""
    if recent_accuracy >= 0.90:
        return HIGH_ACCURACY_INTRO_BACKLOG_CAP
    if recent_accuracy >= 0.80:
        return MID_ACCURACY_INTRO_BACKLOG_CAP
    return PIPELINE_BACKLOG_THRESHOLD


def _introduced_today_count(db: Session, now: datetime) -> int:
    """Count today's acquisition starts for the 30/day intro experiment."""
    from app.services.acquisition_service import true_new_acquisition_episode_filter

    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        db.query(UserLemmaKnowledge)
        .filter(
            UserLemmaKnowledge.acquisition_started_at >= today_start,
            true_new_acquisition_episode_filter(),
        )
        .count()
    )


@dataclass
class WordMeta:
    lemma_id: Optional[int]
    surface_form: str
    gloss_en: Optional[str]
    stability: Optional[float]
    is_due: bool
    is_function_word: bool = False
    is_proper_name: bool = False
    knowledge_state: str = "new"
    # True for acquiring words promoted today with no successful review yet.
    # The comprehensibility gate counts these as 'unknown' so a session full
    # of just-promoted words doesn't read as comprehensible.
    is_fresh_today: bool = False
    sentence_word_id: int | None = None
    sentence_id: int | None = None
    position: int | None = None


@dataclass
class SentenceCandidate:
    sentence_id: int
    sentence: object
    words_meta: list[WordMeta] = field(default_factory=list)
    due_words_covered: set[int] = field(default_factory=set)
    # Every currently actionable obligation that appears on the card, including
    # due words outside the selector's active cohort/lane.  This is deliberately
    # broader than ``due_words_covered``: the review endpoint will still schedule
    # credit for those words, so they contribute to the learner's real workload.
    actionable_due_words_present: set[int] = field(default_factory=set)
    score: float = 0.0
    score_components: dict = field(default_factory=dict)
    selection_reason: str = ""
    selection_order: int = 0
    exact_surface_lemma_ids: set[int] = field(default_factory=set)
    form_recovery_matches: dict[int, dict] = field(default_factory=dict)
    primary_override_lemma_id: int | None = None
    # Private, server-side evidence for interaction telemetry. Never serialize
    # this into selection_info: it contains the learner's exact lapse history.
    recovery_evidence: dict | None = None


def _candidate_due_acquiring_ids(
    candidate: SentenceCandidate,
    remaining_due: set[int],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> set[int]:
    return {
        lemma_id
        for lemma_id in candidate.due_words_covered & remaining_due
        if (
            knowledge_by_id.get(lemma_id) is not None
            and knowledge_by_id[lemma_id].knowledge_state == "acquiring"
        )
    }


def _candidate_has_cold_content(
    candidate: SentenceCandidate,
    cold_lemma_ids: set[int] | None = None,
    canonical_by_id: dict[int, int] | None = None,
) -> bool:
    """Conservatively reject swaps that could add intro workload.

    The exact intro-state gate also considers encounter counters and canonical
    mappings later in the response pipeline. At selection time, treating every
    mapped content word in ``new`` or ``encountered`` state as cold is stricter
    but guarantees a debt-lane swap cannot create an intro card or disappear
    from a speculative response after replacing an otherwise safe card.
    """
    if cold_lemma_ids is not None:
        canonical_by_id = canonical_by_id or {}
        return any(
            word.lemma_id is not None
            and canonical_by_id.get(word.lemma_id, word.lemma_id)
            in cold_lemma_ids
            for word in candidate.words_meta
        )
    return any(
        word.lemma_id is not None
        and not word.is_function_word
        and not word.is_proper_name
        and word.knowledge_state in {"new", "encountered"}
        for word in candidate.words_meta
    )


def _established_lapse_evidence(
    db: Session,
    lapsed_lemma_ids: set[int],
    now: datetime,
) -> dict[int, dict]:
    """Latest lapse evidence for established words currently in Relearning."""
    if not lapsed_lemma_ids:
        return {}
    rows = (
        db.query(ReviewLog)
        .filter(
            ReviewLog.lemma_id.in_(lapsed_lemma_ids),
            ReviewLog.rating == 1,
            or_(
                ReviewLog.is_acquisition.is_(False),
                ReviewLog.is_acquisition.is_(None),
            ),
            ReviewLog.reviewed_at <= now.replace(tzinfo=None),
        )
        .order_by(
            ReviewLog.reviewed_at.desc(),
            ReviewLog.id.desc(),
        )
        .all()
    )
    from app.services.form_recovery_service import is_form_recovery_protected_log

    evidence: dict[int, dict] = {}
    seen_lemma_ids: set[int] = set()
    for row in rows:
        if is_form_recovery_protected_log(row):
            continue
        if row.lemma_id in seen_lemma_ids:
            continue
        # The latest lapse is authoritative even when it is below threshold.
        # Do not scan backward to an older, once-stable lapse and misclassify a
        # currently fragile repeat-failure as established.
        seen_lemma_ids.add(row.lemma_id)
        payload = parse_json_column(row.fsrs_log_json)
        if not isinstance(payload, dict):
            continue
        pre_card = payload.get("pre_card")
        if not isinstance(pre_card, dict):
            continue
        pre_stability = pre_card.get("stability")
        if not isinstance(pre_stability, (int, float)):
            continue
        if float(pre_stability) < ESTABLISHED_LAPSE_MIN_PRE_STABILITY_DAYS:
            continue
        reviewed_at = row.reviewed_at
        if reviewed_at.tzinfo is None:
            reviewed_at = reviewed_at.replace(tzinfo=timezone.utc)
        evidence[row.lemma_id] = {
            "pre_lapse_stability": float(pre_stability),
            "lapsed_at": reviewed_at,
            "lapse_age_days": max(
                0.0,
                (now - reviewed_at).total_seconds() / 86400,
            ),
        }
    return evidence


def _selection_due_ids(
    selected: list[SentenceCandidate],
) -> set[int]:
    due_ids: set[int] = set()
    for candidate in selected:
        due_ids |= candidate.due_words_covered
    return due_ids


def _selection_reviewable_breadth(
    selected: list[SentenceCandidate],
    canonical_by_id: dict[int, int] | None = None,
) -> set[int]:
    """Canonical content words that can earn sentence-review credit."""
    canonical_by_id = canonical_by_id or {}
    lemma_ids: set[int] = set()
    for candidate in selected:
        lemma_ids.update(
            canonical_by_id.get(word.lemma_id, word.lemma_id)
            for word in candidate.words_meta
            if word.lemma_id is not None
            and not word.is_function_word
            and not word.is_proper_name
        )
    return lemma_ids


def _projected_acquisition_repeat_liability(
    selected: list[SentenceCandidate],
    due_lemma_ids: set[int],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> int:
    counts: dict[int, int] = {}
    targets: dict[int, int] = {}
    for candidate in selected:
        for lemma_id in candidate.due_words_covered & due_lemma_ids:
            knowledge = knowledge_by_id.get(lemma_id)
            if not knowledge or knowledge.knowledge_state != "acquiring":
                continue
            counts[lemma_id] = counts.get(lemma_id, 0) + 1
            if lemma_id not in targets:
                targets[lemma_id] = (
                    BOX2_MIN_EXPOSURES
                    if (knowledge.acquisition_box or 1) >= 2
                    else BOX1_MIN_EXPOSURES
                )
    return sum(
        max(0, targets[lemma_id] - count)
        for lemma_id, count in counts.items()
    )


def _apply_dominating_debt_swap(
    selected: list[SentenceCandidate],
    candidates: list[SentenceCandidate],
    target_lemma_ids: list[int],
    due_lemma_ids: set[int],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
    reason: str,
    evidence_by_lemma_id: dict[int, dict] | None = None,
    cold_lemma_ids: set[int] | None = None,
    canonical_by_id: dict[int, int] | None = None,
) -> int | None:
    """Serve one unserved target by a one-for-one globally non-regressing swap.

    The replacement must preserve or improve full-set due coverage and
    all-sentence-word breadth, cannot increase projected acquisition-repeat
    liability, cannot lower sentence quality, and cannot disturb reserved
    exact-surface or generated-passage cards.
    """
    # Compare the same warm subset that a speculative response will return.
    # Exact cold IDs are computed with the shared intro-state helper, including
    # canonical mappings and encounter counters.
    old_observable = [
        candidate
        for candidate in selected
        if not _candidate_has_cold_content(
            candidate,
            cold_lemma_ids,
            canonical_by_id,
        )
    ]
    old_full_due_ids = _selection_due_ids(selected)
    old_full_breadth_ids = _selection_reviewable_breadth(
        selected,
        canonical_by_id,
    )
    old_due_ids = _selection_due_ids(old_observable)
    old_breadth_ids = _selection_reviewable_breadth(
        old_observable,
        canonical_by_id,
    )
    old_full_base = [
        candidate
        for candidate in selected
        if candidate.selection_reason != "acquisition_repeat"
    ]
    old_full_base_due_ids = _selection_due_ids(old_full_base)
    old_full_base_breadth_ids = _selection_reviewable_breadth(
        old_full_base,
        canonical_by_id,
    )
    old_base = [
        candidate
        for candidate in old_observable
        if candidate.selection_reason != "acquisition_repeat"
    ]
    old_base_due_ids = _selection_due_ids(old_base)
    old_base_breadth_ids = _selection_reviewable_breadth(
        old_base,
        canonical_by_id,
    )
    old_liability = _projected_acquisition_repeat_liability(
        selected,
        due_lemma_ids,
        knowledge_by_id,
    )
    for target_lemma_id in target_lemma_ids:
        # A cold-containing card remains in a live response even though a
        # speculative response filters it. Never duplicate a target already
        # served by either response shape.
        if target_lemma_id in old_full_due_ids:
            continue
        target_candidates = sorted(
            (
                candidate
                for candidate in candidates
                if (
                    target_lemma_id in candidate.due_words_covered
                    and getattr(candidate.sentence, "source", None) != "passage"
                )
            ),
            key=lambda candidate: (
                candidate.score,
                -candidate.sentence_id,
            ),
            reverse=True,
        )
        best_swap: tuple | None = None
        for replacement in target_candidates:
            if _candidate_has_cold_content(
                replacement,
                cold_lemma_ids,
                canonical_by_id,
            ):
                continue
            if _candidate_due_acquiring_ids(
                replacement,
                due_lemma_ids,
                knowledge_by_id,
            ):
                continue
            for victim_index, victim in enumerate(selected):
                if (
                    victim.selection_reason
                    in {
                        "acquisition_repeat",
                        "exact_surface_v1",
                        "frequency_due_first",
                        "frequency_due_first_s1",
                        "frequency_due_first_s1b",
                        "generated_passage_seed",
                        "missed_word_recovery_v1",
                        "acquiring_reserved_v1",
                    }
                    or getattr(victim.sentence, "source", None) == "passage"
                    or _candidate_has_cold_content(
                        victim,
                        cold_lemma_ids,
                        canonical_by_id,
                    )
                    or _candidate_due_acquiring_ids(
                        victim,
                        due_lemma_ids,
                        knowledge_by_id,
                    )
                ):
                    continue
                other_selected = [
                    candidate
                    for index, candidate in enumerate(selected)
                    if index != victim_index
                ]
                if _is_near_duplicate_candidate(replacement, other_selected):
                    continue
                proposed = [
                    replacement if index == victim_index else candidate
                    for index, candidate in enumerate(selected)
                ]
                new_observable = [
                    candidate
                    for candidate in proposed
                    if not _candidate_has_cold_content(
                        candidate,
                        cold_lemma_ids,
                        canonical_by_id,
                    )
                ]
                new_full_due_ids = _selection_due_ids(proposed)
                new_full_breadth_ids = _selection_reviewable_breadth(
                    proposed,
                    canonical_by_id,
                )
                new_due_ids = _selection_due_ids(new_observable)
                new_breadth_ids = _selection_reviewable_breadth(
                    new_observable,
                    canonical_by_id,
                )
                new_full_base = [
                    candidate
                    for candidate in proposed
                    if candidate.selection_reason != "acquisition_repeat"
                ]
                new_full_base_due_ids = _selection_due_ids(new_full_base)
                new_full_base_breadth_ids = _selection_reviewable_breadth(
                    new_full_base,
                    canonical_by_id,
                )
                new_base = [
                    candidate
                    for candidate in new_observable
                    if candidate.selection_reason != "acquisition_repeat"
                ]
                new_base_due_ids = _selection_due_ids(new_base)
                new_base_breadth_ids = _selection_reviewable_breadth(
                    new_base,
                    canonical_by_id,
                )
                new_liability = _projected_acquisition_repeat_liability(
                    proposed,
                    due_lemma_ids,
                    knowledge_by_id,
                )
                if len(new_full_due_ids) < len(old_full_due_ids):
                    continue
                if len(new_full_breadth_ids) < len(old_full_breadth_ids):
                    continue
                if len(new_full_base_due_ids) < len(old_full_base_due_ids):
                    continue
                if (
                    len(new_full_base_breadth_ids)
                    < len(old_full_base_breadth_ids)
                ):
                    continue
                if len(new_due_ids) < len(old_due_ids):
                    continue
                if len(new_breadth_ids) < len(old_breadth_ids):
                    continue
                if len(new_base_due_ids) < len(old_base_due_ids):
                    continue
                if len(new_base_breadth_ids) < len(old_base_breadth_ids):
                    continue
                if new_liability > old_liability:
                    continue
                if (
                    _quality_multiplier_for_sentence(replacement.sentence)
                    < _quality_multiplier_for_sentence(victim.sentence)
                ):
                    continue
                rank = (
                    len(new_full_due_ids) - len(old_full_due_ids),
                    len(new_full_breadth_ids) - len(old_full_breadth_ids),
                    len(new_full_base_due_ids) - len(old_full_base_due_ids),
                    (
                        len(new_full_base_breadth_ids)
                        - len(old_full_base_breadth_ids)
                    ),
                    len(new_due_ids) - len(old_due_ids),
                    len(new_breadth_ids) - len(old_breadth_ids),
                    len(new_base_due_ids) - len(old_base_due_ids),
                    len(new_base_breadth_ids) - len(old_base_breadth_ids),
                    old_liability - new_liability,
                    replacement.score,
                    -replacement.sentence_id,
                    victim_index,
                )
                if best_swap is None or rank > best_swap[0]:
                    best_swap = (
                        rank,
                        victim_index,
                        replacement,
                        new_full_due_ids,
                        new_full_breadth_ids,
                        new_full_base_due_ids,
                        new_full_base_breadth_ids,
                        new_due_ids,
                        new_breadth_ids,
                        new_base_due_ids,
                        new_base_breadth_ids,
                        new_liability,
                    )
        if best_swap is None:
            continue
        (
            _,
            victim_index,
            replacement,
            new_full_due_ids,
            new_full_breadth_ids,
            new_full_base_due_ids,
            new_full_base_breadth_ids,
            new_due_ids,
            new_breadth_ids,
            new_base_due_ids,
            new_base_breadth_ids,
            new_liability,
        ) = best_swap
        victim = selected[victim_index]
        replacement.selection_reason = reason
        replacement.selection_order = victim.selection_order
        replacement.primary_override_lemma_id = target_lemma_id
        replacement.score_components = dict(replacement.score_components)
        replacement.score_components.update({
            "workload_neutral_swap_v1": True,
            "swap_due_coverage_delta": (
                len(new_full_due_ids) - len(old_full_due_ids)
            ),
            "swap_all_word_breadth_delta": (
                len(new_full_breadth_ids) - len(old_full_breadth_ids)
            ),
            "swap_base_due_coverage_delta": (
                len(new_full_base_due_ids) - len(old_full_base_due_ids)
            ),
            "swap_base_all_word_breadth_delta": (
                len(new_full_base_breadth_ids)
                - len(old_full_base_breadth_ids)
            ),
            "swap_acquisition_repeat_liability_before": old_liability,
            "swap_acquisition_repeat_liability_after": new_liability,
        })
        evidence = (evidence_by_lemma_id or {}).get(target_lemma_id)
        if evidence:
            replacement.score_components["established_lapse_recovery_v1"] = True
            replacement.recovery_evidence = dict(evidence)
        selected[victim_index] = replacement
        candidates.remove(replacement)
        return target_lemma_id
    return None


def _is_maintenance_passage_candidate(
    candidate: SentenceCandidate,
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> bool:
    """Only FSRS maintenance words are eligible for bundled passage cards."""
    if not candidate.due_words_covered:
        return False
    for lid in candidate.due_words_covered:
        k = knowledge_by_id.get(lid)
        if not k or k.knowledge_state not in PASSAGE_REVIEW_STATES:
            return False
    return True


def _candidate_group_due_density(group: list[SentenceCandidate]) -> float:
    if not group:
        return 0.0
    return len(_candidate_group_due_ids(group)) / len(group)


def _candidate_group_due_ids(group: list[SentenceCandidate]) -> set[int]:
    due_ids: set[int] = set()
    for candidate in group:
        due_ids |= candidate.due_words_covered
    return due_ids


def _is_viable_maintenance_passage_group(
    group: list[SentenceCandidate],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> bool:
    """Passage cards must earn their reading cost with enough due reviews."""
    if len(group) < PASSAGE_MIN_SENTENCES:
        return False
    if len(_candidate_group_due_ids(group)) < PASSAGE_MIN_DUE_WORDS:
        return False
    due_members = [c for c in group if c.due_words_covered]
    return bool(due_members) and all(
        _is_maintenance_passage_candidate(c, knowledge_by_id)
        for c in due_members
    )


def _maintenance_passage_sort_key(group: list[SentenceCandidate]) -> tuple:
    due_count = len(_candidate_group_due_ids(group))
    return (
        due_count >= PASSAGE_PREFERRED_DUE_WORDS,
        due_count,
        _candidate_group_due_density(group),
        max((c.sentence_id for c in group), default=0),
    )


def _group_maintenance_passages(
    ordered: list[SentenceCandidate],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> list[list[SentenceCandidate]]:
    """Bundle generated maintenance-passage rows into passage cards.

    Acquisition cards remain single-sentence so fragile box-1/box-2 words keep
    the fast, focused repetitions they need. Standalone generated/book/corpus
    review sentences must not be opportunistically bundled here: a passage card
    only earns its extra reading cost when the rows were authored as one
    cohesive story.
    """
    groups: list[list[SentenceCandidate]] = []
    used_sentence_ids: set[int] = set()

    for candidate in ordered:
        if candidate.sentence_id in used_sentence_ids:
            continue
        story_id = getattr(candidate.sentence, "story_id", None)
        source = getattr(candidate.sentence, "source", None)
        if (
            story_id
            and source == "passage"
        ):
            story_group = [
                c for c in ordered
                if c.sentence_id not in used_sentence_ids
                and getattr(c.sentence, "story_id", None) == story_id
                and getattr(c.sentence, "source", None) == "passage"
            ]
            story_group.sort(key=lambda c: c.sentence_id)
            group = story_group[:PASSAGE_MAX_SENTENCES]
            if _is_viable_maintenance_passage_group(group, knowledge_by_id):
                groups.append(group)
                used_sentence_ids.update(c.sentence_id for c in group)
                continue

        groups.append([candidate])

    return groups


def _best_generated_passage_seeds(
    candidates: list[SentenceCandidate],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
    max_groups: int = PASSAGE_MAX_CARDS_PER_SESSION,
) -> list[list[SentenceCandidate]]:
    groups: dict[int, list[SentenceCandidate]] = {}
    for candidate in candidates:
        story_id = getattr(candidate.sentence, "story_id", None)
        if (
            story_id
            and getattr(candidate.sentence, "source", None) == "passage"
        ):
            groups.setdefault(story_id, []).append(candidate)

    viable = []
    for group in groups.values():
        sorted_group = sorted(group, key=lambda c: c.sentence_id)[:PASSAGE_MAX_SENTENCES]
        if _is_viable_maintenance_passage_group(sorted_group, knowledge_by_id):
            viable.append(sorted_group)
    if not viable:
        return []
    viable.sort(key=_maintenance_passage_sort_key, reverse=True)
    selected: list[list[SentenceCandidate]] = []
    covered_due_ids: set[int] = set()
    for group in viable:
        group_due_ids = _candidate_group_due_ids(group)
        if selected and not (group_due_ids - covered_due_ids):
            continue
        selected.append(group)
        covered_due_ids |= group_due_ids
        if len(selected) >= max(0, max_groups):
            break
    return selected


def _best_generated_passage_seed(
    candidates: list[SentenceCandidate],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> list[SentenceCandidate]:
    """Backward-compatible single best group for diagnostics and older tests."""
    groups = _best_generated_passage_seeds(candidates, knowledge_by_id, max_groups=1)
    return groups[0] if groups else []


_GRAMMAR_ABBREV = {
    "singular": "sg.", "dual": "du.", "plural_sound": "pl.", "plural_broken": "pl.",
    "masculine": "m.", "feminine": "f.",
    "past": "past", "present": "pres.", "imperative": "impr.",
    "form_1": "I", "form_2": "II", "form_3": "III", "form_4": "IV",
    "form_5": "V", "form_6": "VI", "form_7": "VII", "form_8": "VIII",
    "form_9": "IX", "form_10": "X",
    "definite_article": "def.", "attached_pronouns": "+pron",
    "proclitic_prepositions": "+prep",
}


def _compact_grammar_tags(features_json) -> list[str]:
    """Convert grammar feature keys to compact display abbreviations."""
    feats = parse_json_column(features_json, default=[])
    if not isinstance(feats, list):
        return []
    return [_GRAMMAR_ABBREV[f] for f in feats if f in _GRAMMAR_ABBREV]


def _get_stability(knowledge: Optional[UserLemmaKnowledge]) -> float:
    if not knowledge or not knowledge.fsrs_card_json:
        return 0.0
    card_data = parse_json_column(knowledge.fsrs_card_json)
    return card_data.get("stability") or 0.0


def _get_due_dt(knowledge: UserLemmaKnowledge) -> Optional[datetime]:
    card_data = parse_json_column(knowledge.fsrs_card_json)
    if not card_data:
        return None
    due_str = card_data.get("due")
    if not due_str:
        return None
    dt = datetime.fromisoformat(due_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _overdue_escalation(due_word_ids: set[int], overdue_days_map: dict[int, float]) -> float:
    """Score multiplier for sentences covering overdue words.

    Words overdue by more than OVERDUE_ESCALATION_DAYS get a growing multiplier
    (up to OVERDUE_ESCALATION_MAX) so they can compete with multi-word sentences.
    Uses the max overdue value among covered words.
    """
    if not due_word_ids:
        return 1.0
    max_overdue = max(overdue_days_map.get(lid, 0.0) for lid in due_word_ids)
    if max_overdue <= OVERDUE_ESCALATION_DAYS:
        return 1.0
    # Linear ramp: 1.0 at threshold, OVERDUE_ESCALATION_MAX at threshold + 14 days
    escalation = 1.0 + (max_overdue - OVERDUE_ESCALATION_DAYS) / 14.0 * (OVERDUE_ESCALATION_MAX - 1.0)
    return min(escalation, OVERDUE_ESCALATION_MAX)


def _history_lapse_risk_scores(
    db: Session,
    due_lemma_ids: set[int],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
    stability_map: dict[int, float],
    overdue_days_map: dict[int, float],
    at: datetime,
) -> dict[int, float]:
    """Rank due obligations using evidence available before this session.

    This is intentionally an interpretable risk index, not a claim that the
    July full-history model's coefficients remain calibrated forever. It uses
    the same signals that made full history outperform recency alone: recent
    and lifetime failures, practice distributed across days, state, and
    overdue pressure relative to stability.
    """
    if not due_lemma_ids:
        return {}
    # Keep lifetime distribution aggregation in SQLite, but fetch individual
    # observations only from the recent window. Lifetime success/failure is
    # already represented by ULK counters; pulling every historical log row
    # added ~0.6s to a cold production-snapshot session build.
    distribution_rows = (
        db.query(
            ReviewLog.lemma_id,
            func.count(ReviewLog.id),
            func.count(func.distinct(func.date(ReviewLog.reviewed_at))),
        )
        .filter(ReviewLog.lemma_id.in_(due_lemma_ids))
        .group_by(ReviewLog.lemma_id)
        .all()
    )
    distribution_by_lemma = {
        int(lemma_id): (int(review_count), int(distinct_days))
        for lemma_id, review_count, distinct_days in distribution_rows
    }

    rows = (
        db.query(
            ReviewLog.lemma_id,
            ReviewLog.rating,
            ReviewLog.reviewed_at,
            ReviewLog.fsrs_log_json,
        )
        .filter(
            ReviewLog.lemma_id.in_(due_lemma_ids),
            ReviewLog.reviewed_at >= (at - timedelta(days=60)).replace(
                tzinfo=None
            ),
        )
        .order_by(ReviewLog.lemma_id, ReviewLog.reviewed_at, ReviewLog.id)
        .all()
    )
    histories: dict[int, list[tuple[int, datetime]]] = {}
    for lemma_id, rating, reviewed_at, metadata in rows:
        payload = parse_json_column(metadata)
        if isinstance(payload, dict) and payload.get("form_recovery_protected"):
            continue
        if reviewed_at is None:
            continue
        if reviewed_at.tzinfo is None:
            reviewed_at = reviewed_at.replace(tzinfo=timezone.utc)
        histories.setdefault(lemma_id, []).append((int(rating), reviewed_at))

    scores: dict[int, float] = {}
    for lemma_id in due_lemma_ids:
        knowledge = knowledge_by_id.get(lemma_id)
        history = histories.get(lemma_id, [])
        recent = history[-8:]
        recent_failure_rate = (
            sum(1 for rating, _ in recent if rating <= 2) / len(recent)
            if recent
            else 0.5
        )
        lifetime_seen = max(0, int((knowledge.times_seen if knowledge else 0) or 0))
        lifetime_correct = max(
            0,
            min(
                lifetime_seen,
                int((knowledge.times_correct if knowledge else 0) or 0),
            ),
        )
        lifetime_failure_rate = (
            (lifetime_seen - lifetime_correct + 1) / (lifetime_seen + 4)
            if lifetime_seen
            else 0.5
        )
        review_count, distinct_days = distribution_by_lemma.get(lemma_id, (0, 0))
        evidence_target = min(8, review_count)
        distribution_deficit = (
            1.0 - min(1.0, distinct_days / evidence_target)
            if evidence_target
            else 0.5
        )
        stability = max(0.25, float(stability_map.get(lemma_id, 0.25)))
        overdue_pressure = min(
            1.0,
            max(0.0, float(overdue_days_map.get(lemma_id, 0.0))) / stability,
        )
        risk = (
            0.45 * recent_failure_rate
            + 0.25 * lifetime_failure_rate
            + 0.20 * overdue_pressure
            + 0.10 * distribution_deficit
        )
        state = knowledge.knowledge_state if knowledge else None
        if state == "lapsed":
            risk = max(risk, 0.95)
        elif state == "acquiring":
            risk = max(risk, 0.90)
        elif state == "learning":
            risk = max(risk, 0.60)
        scores[lemma_id] = round(min(1.0, max(0.0, risk)), 4)
    return scores


def _history_risk_multiplier(
    due_word_ids: set[int],
    risk_scores: dict[int, float],
) -> float:
    if not due_word_ids or not risk_scores:
        return 1.0
    return 1.0 + 1.25 * max(risk_scores.get(lid, 0.0) for lid in due_word_ids)


def _due_priority_sort_key(
    lemma_id: int,
    frequency_rank_map: dict[int, int],
    overdue_days_map: dict[int, float],
    risk_scores: dict[int, float],
) -> tuple:
    if not low_energy_maintenance_enabled():
        return frequency_priority_sort_key(
            lemma_id,
            frequency_rank_map,
            overdue_days_map,
        )
    frequency_rank = frequency_rank_map.get(lemma_id, 1_000_000_000)
    return (
        -risk_scores.get(lemma_id, 0.0),
        -overdue_days_map.get(lemma_id, 0.0),
        frequency_rank,
        lemma_id,
    )


def _within_due_density_cap(due_word_ids: set[int]) -> bool:
    return (
        not low_energy_maintenance_enabled()
        or len(due_word_ids) <= MAX_DUE_WORDS_PER_SENTENCE_CARD
    )


def _recent_named_confusion_pairs(
    db: Session,
    due_lemma_ids: set[int],
    canonical_by_id: dict[int, int],
    now: datetime,
) -> list[dict]:
    """Return the newest actionable named confusion for each due canonical."""
    if not due_lemma_ids:
        return []
    cutoff = (now - timedelta(days=CONFUSION_CONTEXT_WINDOW_DAYS)).replace(
        tzinfo=None
    )
    rows = (
        db.query(ConfusionCapture)
        .filter(ConfusionCapture.captured_at >= cutoff)
        .order_by(ConfusionCapture.captured_at.desc(), ConfusionCapture.id.desc())
        .all()
    )
    pairs: list[dict] = []
    seen_targets: set[int] = set()
    for row in rows:
        target_id = resolve_canonical_via_map(
            row.failed_lemma_id,
            canonical_by_id,
        )
        confusor_raw = row.resolved_lemma_id or row.confused_with_lemma_id
        if target_id not in due_lemma_ids or not confusor_raw:
            continue
        confusor_id = resolve_canonical_via_map(confusor_raw, canonical_by_id)
        if confusor_id == target_id or target_id in seen_targets:
            continue
        captured_at = row.captured_at
        if captured_at.tzinfo is None:
            captured_at = captured_at.replace(tzinfo=timezone.utc)
        seen_targets.add(target_id)
        pairs.append({
            "capture_id": row.id,
            "target_lemma_id": target_id,
            "confusor_lemma_id": confusor_id,
            "trigger_sentence_id": row.sentence_id,
            "captured_at": captured_at,
        })
    return pairs


def _candidate_effective_lemma_ids(
    candidate: SentenceCandidate,
    canonical_by_id: dict[int, int],
) -> set[int]:
    return {
        resolve_canonical_via_map(word.lemma_id, canonical_by_id)
        for word in candidate.words_meta
        if word.lemma_id is not None
    }


def _relax_due_dense_penalty(value: float, due_overlap_count: int) -> float:
    """Relax freshness/diversity penalties for genuinely due-dense sentences."""
    if due_overlap_count >= 2:
        return max(value, 0.8)
    return value


def _filter_due_ids_for_frequency_lanes(
    db: Session,
    due_lemma_ids: set[int],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
    overdue_days_map: dict[int, float],
    limit: int,
) -> tuple[set[int], set[int], set[int], set[int], dict[int, int]]:
    if not due_lemma_ids:
        return set(), set(), set(), set(), {}
    lemmas = {
        l.lemma_id: l
        for l in db.query(Lemma).filter(Lemma.lemma_id.in_(due_lemma_ids)).all()
    }
    ranks = lane_ranks(db, due_lemma_ids)
    main_due: set[int] = set()
    slow_due: set[int] = set()
    for lid in due_lemma_ids:
        k = knowledge_by_id.get(lid)
        if not k:
            continue
        if ranks.is_main(k, lemmas.get(lid)):
            main_due.add(lid)
        else:
            slow_due.add(lid)
    priority_ranks = effective_frequency_ranks(db, due_lemma_ids)
    slow_sample = select_slow_lane_sample(slow_due, overdue_days_map, limit, priority_ranks)
    scheduled = main_due | slow_sample
    if slow_due:
        logger.info(
            "Frequency lanes: main=%s slow_total=%s slow_scheduled=%s",
            len(main_due), len(slow_due), len(slow_sample),
        )
    return scheduled, main_due, slow_due, slow_sample, priority_ranks


def _difficulty_match_quality(
    weakest_stability: float,
    scaffold_stabilities: list[float],
) -> float:
    """Score how well scaffold words match the difficulty needs of the weakest due word.

    Thresholds are low to work for early learners (days/weeks of study).
    Scaffold words just need to be somewhat more stable than the weakest due word.
    """
    if not scaffold_stabilities:
        return 1.0

    avg_scaffold = sum(scaffold_stabilities) / len(scaffold_stabilities)

    if weakest_stability < 0.5:
        # Very fragile word: prefer scaffolds with at least 1 day stability
        if any(s < 0.5 for s in scaffold_stabilities):
            return 0.3
        return 1.0
    elif weakest_stability < 3.0:
        # Still shaky: scaffolds should average above weakest
        if avg_scaffold < weakest_stability:
            return 0.5
        return 1.0
    else:
        return 1.0


def _grammar_fit(
    grammar_features: list[str],
    grammar_exposure: dict[str, dict],
) -> float:
    """Compute grammar fit multiplier for a sentence.

    Returns 0.8-1.1 based on how well the sentence's grammar features
    match the user's grammar comfort level.
    """
    if not grammar_features:
        return 1.0

    multipliers: list[float] = []
    for feat_key in grammar_features:
        exp = grammar_exposure.get(feat_key)
        if exp is None:
            # Never seen and not introduced — slight penalty
            multipliers.append(0.8)
        elif exp.get("introduced") and exp.get("comfort", 0) < 0.3:
            # Introduced but low comfort — neutral
            multipliers.append(1.0)
        elif exp.get("comfort", 0) >= 0.5:
            # Comfortable — slight bonus
            multipliers.append(1.1)
        elif exp.get("comfort", 0) >= 0.3:
            # Moderate comfort — neutral
            multipliers.append(1.0)
        else:
            # Seen but not introduced and low comfort
            if exp.get("introduced"):
                multipliers.append(1.0)
            else:
                multipliers.append(0.8)

    # Average the multipliers
    return sum(multipliers) / len(multipliers)


FRESHNESS_BASELINE = 5  # reviews at which penalty starts


def _scaffold_freshness(
    words_meta: list[WordMeta],
    knowledge_map: dict[int, "UserLemmaKnowledge"],
) -> float:
    """Penalize sentences whose scaffold words are over-reviewed.

    For each non-due, non-function scaffold word, compute
    penalty = min(1.0, FRESHNESS_BASELINE / max(times_seen, 1)).
    Aggregate via geometric mean, floored at 0.3.

    Effect: scaffold word seen 5× → 1.0 (no penalty),
    10× → 0.5, 50× → 0.1 (floored to 0.1 at sentence level).
    """
    scaffold = [
        w for w in words_meta
        if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name
    ]
    if not scaffold:
        return 1.0

    product = 1.0
    for w in scaffold:
        k = knowledge_map.get(w.lemma_id)
        times_seen = (k.times_seen or 0) if k else 0
        penalty = min(1.0, FRESHNESS_BASELINE / max(times_seen, 1))
        product *= penalty

    geo_mean = product ** (1.0 / len(scaffold))
    return max(0.1, geo_mean)


def compute_sentence_diversity_score(
    words_meta: list[WordMeta],
    knowledge_map: dict[int, UserLemmaKnowledge],
    session_scaffold_counts: dict[int, int] | None = None,
) -> dict:
    """Compute per-sentence diversity metrics for logging."""
    scaffold = [
        w for w in words_meta
        if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name
    ]
    unique_scaffold_count = len({w.lemma_id for w in scaffold})

    freshness = _scaffold_freshness(words_meta, knowledge_map)

    if session_scaffold_counts and scaffold:
        low_reuse = sum(
            1 for w in scaffold
            if session_scaffold_counts.get(w.lemma_id, 0) <= 1
        )
        scaffold_uniqueness = low_reuse / len(scaffold)
    else:
        scaffold_uniqueness = 1.0

    diversity_score = (freshness * scaffold_uniqueness) ** 0.5

    return {
        "diversity_score": round(diversity_score, 3),
        "scaffold_uniqueness": round(scaffold_uniqueness, 3),
        "scaffold_freshness": round(freshness, 3),
        "unique_scaffold_count": unique_scaffold_count,
    }


def _is_near_duplicate_of_selected(candidate, selected_lemma_sets: list[set[int]]) -> bool:
    """True if candidate's lemma set has Jaccard >= JACCARD_VETO_THRESHOLD with any prior."""
    cand_lemmas = {w.lemma_id for w in candidate.words_meta if w.lemma_id}
    if not cand_lemmas:
        return False
    for prior in selected_lemma_sets:
        if not prior:
            continue
        union = cand_lemmas | prior
        if not union:
            continue
        jacc = len(cand_lemmas & prior) / len(union)
        if jacc >= JACCARD_VETO_THRESHOLD:
            return True
    return False


def _sentence_text_fingerprint(text: str | None) -> str:
    """Normalize Arabic sentence text for exact/similarity duplicate checks."""
    if not text:
        return ""
    bare = normalize_alef(strip_tatweel(strip_diacritics(text)))
    bare = strip_punctuation(bare)
    return " ".join(bare.split())


def _canonical_id_for_word(
    lemma_id: int | None,
    lemma_map: dict[int, Lemma],
) -> int | None:
    """Return the root canonical ID for a lemma, following multi-hop chains."""
    if not lemma_id:
        return None
    current = lemma_map.get(lemma_id)
    seen: set[int] = set()
    while current and current.canonical_lemma_id and current.canonical_lemma_id not in seen:
        seen.add(current.lemma_id)
        next_id = current.canonical_lemma_id
        next_lemma = lemma_map.get(next_id)
        if not next_lemma:
            return next_id if next_id != lemma_id else None
        current = next_lemma
    if current and current.lemma_id != lemma_id:
        return current.lemma_id
    return None


def _is_text_near_duplicate(candidate_text: str | None, selected_texts: list[str]) -> bool:
    """Catch surface-near-identical sentences that lemma-set Jaccard can miss."""
    cand_fp = _sentence_text_fingerprint(candidate_text)
    if not cand_fp:
        return False
    cand_tokens = set(cand_fp.split())
    for selected_text in selected_texts:
        prior_fp = _sentence_text_fingerprint(selected_text)
        if not prior_fp:
            continue
        if cand_fp == prior_fp:
            return True
        prior_tokens = set(prior_fp.split())
        union = cand_tokens | prior_tokens
        token_jacc = len(cand_tokens & prior_tokens) / len(union) if union else 0.0
        if token_jacc >= TEXT_TOKEN_VETO_THRESHOLD:
            return True
        if SequenceMatcher(None, cand_fp, prior_fp).ratio() >= TEXT_VETO_RATIO:
            return True
    return False


def _is_near_duplicate_candidate(
    candidate,
    selected: list[SentenceCandidate],
) -> bool:
    selected_lemma_sets = [
        {w.lemma_id for w in s.words_meta if w.lemma_id} for s in selected
    ]
    if _is_near_duplicate_of_selected(candidate, selected_lemma_sets):
        return True
    selected_texts = [getattr(s.sentence, "arabic_text", "") for s in selected]
    return _is_text_near_duplicate(getattr(candidate.sentence, "arabic_text", ""), selected_texts)


def _auto_introduce_words(
    db: Session,
    slots_needed: int,
    knowledge_by_id: dict[int, UserLemmaKnowledge],
    now: datetime,
    skip_material_gen: bool = False,
) -> list[int]:
    """Auto-introduce new words to fill an undersized session.

    The only throttle is: how many more words does the session need?
    No global cap on acquiring count — if words aren't due yet, they're
    not competing for session space. The session limit is the natural cap.

    Accuracy-based throttle still applies: if the learner is struggling,
    slow down introduction rate.
    """

    if slots_needed <= 0:
        return []

    # Adaptive introduction rate based on recent accuracy
    recent_reviews = (
        db.query(ReviewLog)
        .filter(ReviewLog.reviewed_at >= now - timedelta(days=2))
        .all()
    )
    if len(recent_reviews) >= 10:
        correct = sum(1 for r in recent_reviews if r.rating >= 3)
        accuracy = correct / len(recent_reviews)
        accuracy_slots = _intro_slots_for_accuracy(accuracy)
        if accuracy_slots == 0:
            logger.info(
                f"Auto-intro paused: recent accuracy {accuracy:.0%} < {AUTO_INTRO_ACCURACY_FLOOR:.0%}"
            )
            return []
    else:
        accuracy = None
        accuracy_slots = 4  # conservative default with insufficient data

    daily_intro_remaining = max(0, DAILY_AUTO_INTRO_TARGET - _introduced_today_count(db, now))
    if daily_intro_remaining <= 0:
        return []

    slots = min(
        accuracy_slots,
        slots_needed,
        MAX_AUTO_INTRO_PER_SESSION,
        daily_intro_remaining,
    )
    if slots <= 0:
        return []

    from app.services.word_selector import select_next_words, introduce_word
    from app.services.material_generator import generate_material_for_word
    from app.services.topic_service import ensure_active_topic

    active_topic = ensure_active_topic(db)
    # Request extra candidates since we filter out names/sounds and low tiers
    candidates = select_next_words(db, count=slots + 10, domain=active_topic)
    # Never auto-introduce names, onomatopoeia, or function words
    candidates = [c for c in candidates if c.get("word_category") not in ("proper_name", "onomatopoeia")]
    candidates = [
        c
        for c in candidates
        if not is_function_word_lemma(
            c.get("lemma_ar_bare"), c.get("function_word_override")
        )
    ]

    # Low-tier gate: when box-1 backlog is large, do not introduce wiktionary /
    # story_import / unsourced words. Forces focus on frequency core, textbook,
    # book, and duolingo until the actively encountered backlog clears.
    box1_count = (
        db.query(UserLemmaKnowledge)
        .filter(
            maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring",
            UserLemmaKnowledge.acquisition_box == 1,
        )
        .count()
    )
    if box1_count > LOW_TIER_BLOCK_BACKLOG:
        before = len(candidates)
        candidates = [
            c for c in candidates
            if c.get("score_breakdown", {}).get("priority_tier") not in LOW_TIER_INTRO_SOURCES
        ]
        if before != len(candidates):
            logger.info(
                f"Low-tier intro gate active: box-1 backlog={box1_count} > {LOW_TIER_BLOCK_BACKLOG}, "
                f"filtered {before - len(candidates)} low-tier candidates"
            )

    if not candidates:
        return []

    introduced_ids: list[int] = []
    for cand in candidates[:slots]:
        lid = cand["lemma_id"]
        tier = cand.get("score_breakdown", {}).get("priority_tier", "")
        if tier.startswith("book_p"):
            intro_source = "book"
        elif tier.startswith("freq_core_"):
            intro_source = "frequency_core"
        elif tier == "active_story":
            intro_source = "story_import"
        elif tier in ("textbook_scan", "duolingo"):
            intro_source = tier
        else:
            intro_source = "auto_intro"
        story_id = cand.get("story_id")
        try:
            result = introduce_word(db, lid, source=intro_source, due_immediately=True)
            if result.get("already_known") or result.get("state") != "acquiring":
                continue
            if story_id:
                lemma = db.query(Lemma).filter(Lemma.lemma_id == lid).first()
                if lemma and not lemma.source_story_id:
                    lemma.source_story_id = story_id
                    db.commit()
            introduced_ids.append(lid)
            logger.info(f"Auto-introduced word {lid}: {cand.get('lemma_ar', '?')} source={intro_source}")

            if not skip_material_gen:
                try:
                    generate_material_for_word(lid, needed=2)
                except Exception:
                    logger.warning(f"Material generation failed for auto-intro {lid}")
        except Exception:
            logger.warning(f"Failed to auto-introduce word {lid}")

    if introduced_ids:
        from app.services.interaction_logger import log_interaction
        log_interaction(
            event="auto_introduce",
            count=len(introduced_ids),
            lemma_ids=introduced_ids,
            accuracy=round(accuracy, 3) if accuracy is not None else None,
            accuracy_slots=accuracy_slots,
            slots_needed=slots_needed,
        )

    return introduced_ids


def _reserved_intro_slots(db: Session, now: datetime, limit: int, acquiring_count: int) -> int:
    """New-word slots reserved even when the due queue is full.

    Keeps vocabulary growing when reviews pile up, but returns 0 when the
    acquiring pipeline is overloaded for the learner's recent accuracy, when
    accuracy is below the floor, or when today's target is already met.
    """
    accuracy_slots = _get_accuracy_intro_slots(db, now)
    # Dynamic backlog threshold: scale with accuracy so high-performing learners
    # aren't starved of new words by an inflow they can clearly handle.
    recent_reviews = (
        db.query(ReviewLog)
        .filter(ReviewLog.reviewed_at >= (now - timedelta(days=2)).replace(tzinfo=None))
        .all()
    )
    if len(recent_reviews) >= 10:
        recent_accuracy = sum(1 for r in recent_reviews if r.rating >= 3) / len(recent_reviews)
    else:
        recent_accuracy = 0.80  # conservative default
    effective_threshold = _intro_backlog_threshold_for_accuracy(recent_accuracy)

    daily_intro_remaining = max(0, DAILY_AUTO_INTRO_TARGET - _introduced_today_count(db, now))
    if (
        daily_intro_remaining > 0
        and accuracy_slots > 0
        and acquiring_count <= effective_threshold
    ):
        reserved_intro = max(1, int(limit * INTRO_RESERVE_FRACTION))
        return min(accuracy_slots, reserved_intro, daily_intro_remaining)
    if daily_intro_remaining <= 0:
        logger.info(
            f"Auto-intro reserved slots suppressed: daily target "
            f"{DAILY_AUTO_INTRO_TARGET} already reached"
        )
    elif acquiring_count > effective_threshold:
        logger.info(
            f"Auto-intro reserved slots suppressed: {acquiring_count} acquiring "
            f"> {effective_threshold} threshold (accuracy={recent_accuracy:.0%})"
        )
    return 0


def introduce_reserved_words(db: Session, now: datetime | None = None, limit: int = 10) -> list[int]:
    """Run the reserved-slot introduction outside a session build.

    Prefetched (speculative) builds never introduce words, and the phone reads
    sessions from its prefetched queue, so introduction is triggered by real
    reviews (``intake_pass``). The gates and budgets are the session build's.
    Sentences come from ``warm_sentence_cache``; the words then appear in later
    builds like any other acquiring word.
    """
    now = now or datetime.now(timezone.utc)
    acquiring_count = (
        db.query(UserLemmaKnowledge)
        .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring")
        .count()
    )
    slots = _reserved_intro_slots(db, now, limit, acquiring_count)
    introduced = _auto_introduce_words(db, slots, {}, now, skip_material_gen=True)
    return introduced + introduce_frequent_words(db, now)


def introduce_frequent_words(db: Session, now: datetime | None = None) -> list[int]:
    """Start frequent words under ``frequent_word_intake_v1``.

    The allowance is checked again inside ``start_acquisition``; this pass only
    picks the candidates, most frequent first, a few per reviewed session.
    """
    from app.services.frequent_intake import (
        FREQUENT_NEW_PER_PASS,
        frequent_lemma_ids,
        frequent_new_room,
    )
    from app.services.word_selector import introduce_word, select_next_words

    now = now or datetime.now(timezone.utc)
    room = min(frequent_new_room(db, now), FREQUENT_NEW_PER_PASS)
    if room <= 0 or _get_accuracy_intro_slots(db, now) == 0:
        return []
    candidates = [
        c
        for c in select_next_words(db, count=room + 20)
        if c.get("word_category") not in ("proper_name", "onomatopoeia")
        and not is_function_word_lemma(c.get("lemma_ar_bare"), c.get("function_word_override"))
    ]
    frequent = frequent_lemma_ids(db, {c["lemma_id"] for c in candidates})
    introduced: list[int] = []
    for cand in candidates:
        if len(introduced) >= room:
            break
        lid = cand["lemma_id"]
        if lid not in frequent:
            continue
        try:
            result = introduce_word(db, lid, source="frequency_core", due_immediately=True)
        except Exception:
            logger.warning(f"Failed to introduce frequent word {lid}")
            continue
        if result.get("state") == "acquiring" and not result.get("already_known"):
            introduced.append(lid)
    if introduced:
        from app.services.interaction_logger import log_interaction

        log_interaction(
            event="frequent_word_intake",
            count=len(introduced),
            lemma_ids=introduced,
        )
    return introduced


def build_session(
    db: Session,
    limit: int = 10,
    mode: str = "reading",
    log_events: bool = True,
    exclude_sentence_ids: set[int] | None = None,
    allow_intro_mutations: bool = True,
    selector_policy: str = SELECTOR_POLICY_RECOVERY,
    at: datetime | None = None,
) -> dict:
    """Assemble a sentence-based review session.

    Returns a dict matching SentenceSessionOut schema:
    {session_id, items, total_due_words, covered_due_words}
    """
    import logging
    logger = logging.getLogger(__name__)
    if selector_policy not in SELECTOR_POLICIES:
        raise ValueError(f"Unknown selector policy: {selector_policy}")
    session_id = str(uuid.uuid4())
    now = at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    # Load tashkeel settings
    tashkeel_settings = db.query(LearnerSettings).first()
    tashkeel_mode = (tashkeel_settings.tashkeel_mode if tashkeel_settings else None) or "always"
    tashkeel_threshold = (tashkeel_settings.tashkeel_stability_threshold if tashkeel_settings else None) or 30.0

    # Comprehension-aware recency cutoffs. Failed sentences can be re-shown
    # quickly so the learner gets a positive review. An understood sentence is
    # finished in this mode: future reviews of its words must use new context,
    # otherwise recognition of a distinctive sentence masquerades as recall of
    # the vocabulary. Listening and reading keep independent evidence columns,
    # so a sentence understood in reading may still be useful once in listening.
    # Legacy rows with a shown timestamp but no comprehension signal retain a
    # conservative cooldown rather than disappearing forever.
    cutoff_unrated = now - timedelta(days=30)
    cutoff_partial = now - timedelta(hours=4)
    cutoff_no_idea = now - timedelta(minutes=30)

    # 1. Fetch all word knowledge (exclude only suspended)
    # Encountered words are included so the comprehensibility gate can
    # treat them as passive vocabulary (seen but not yet formally studied).
    all_knowledge = (
        db.query(UserLemmaKnowledge)
        .filter(
            maintenance_clause(), UserLemmaKnowledge.knowledge_state != "suspended",
        )
        .all()
    )

    due_lemma_ids: set[int] = set()
    stability_map: dict[int, float] = {}
    knowledge_by_id: dict[int, UserLemmaKnowledge] = {k.lemma_id: k for k in all_knowledge}

    # Build inert lemma ID sets + canonical chain map in one full Lemma scan.
    function_word_lemma_ids: set[int] = set()
    proper_name_lemma_ids: set[int] = set()
    lemma_bare_map: dict[int, str | None] = {}
    canonical_chain: dict[int, int | None] = {}
    for row in db.query(
        Lemma.lemma_id,
        Lemma.lemma_ar_bare,
        Lemma.canonical_lemma_id,
        Lemma.word_category,
        Lemma.function_word_override,
    ).all():
        lemma_bare_map[row.lemma_id] = row.lemma_ar_bare
        canonical_chain[row.lemma_id] = row.canonical_lemma_id
        if row.word_category == "proper_name":
            proper_name_lemma_ids.add(row.lemma_id)
        if is_function_word_lemma(
            row.lemma_ar_bare, row.function_word_override
        ):
            function_word_lemma_ids.add(row.lemma_id)

    # Variants whose canonical is already known/learning must not enter the
    # schedule. The review pipeline credits the canonical (sentence_review_service.py
    # line ~182), so the variant's own box never advances — sentences keep
    # reappearing under "rescue" forever. Mirror of the guard already in
    # _build_intro_cards (line ~1683-1688). Drop them from `all_knowledge` so
    # every downstream consumer (almost_due_fill, fallback paths, etc.) sees
    # the same filtered view.
    overshadowed_variants: set[int] = set()
    for k in all_knowledge:
        canon_id = resolve_canonical_via_map(k.lemma_id, canonical_chain)
        if canon_id != k.lemma_id:
            canon_ulk = knowledge_by_id.get(canon_id)
            if canon_ulk and canon_ulk.knowledge_state in ("known", "learning"):
                overshadowed_variants.add(k.lemma_id)
    if overshadowed_variants:
        all_knowledge = [k for k in all_knowledge if k.lemma_id not in overshadowed_variants]
        for vid in overshadowed_variants:
            knowledge_by_id.pop(vid, None)

    inert_lemma_ids = function_word_lemma_ids | proper_name_lemma_ids
    if inert_lemma_ids:
        all_knowledge = [k for k in all_knowledge if k.lemma_id not in inert_lemma_ids]
        for lid in inert_lemma_ids:
            knowledge_by_id.pop(lid, None)

    overdue_days_map: dict[int, float] = {}  # lemma_id → days past due

    for k in all_knowledge:
        if k.knowledge_state == "encountered":
            continue  # passive vocab — not due, not scheduled
        if k.knowledge_state == "acquiring":
            # Acquisition words use box-based pseudo-stability for difficulty matching
            box = k.acquisition_box or 1
            pseudo_stability = {1: 0.1, 2: 0.5, 3: 2.0}.get(box, 0.1)
            stability_map[k.lemma_id] = pseudo_stability
            # Check if acquisition review is due (naive→aware conversion for SQLite)
            if k.acquisition_next_due:
                acq_due = k.acquisition_next_due
                if acq_due.tzinfo is None:
                    acq_due = acq_due.replace(tzinfo=timezone.utc)
                if acq_due <= now:
                    due_lemma_ids.add(k.lemma_id)
                    overdue_days_map[k.lemma_id] = (now - acq_due).total_seconds() / 86400
        elif k.fsrs_card_json:
            stability_map[k.lemma_id] = _get_stability(k)
            due_dt = _get_due_dt(k)
            if due_dt and due_dt <= now:
                due_lemma_ids.add(k.lemma_id)
                overdue_days_map[k.lemma_id] = (now - due_dt).total_seconds() / 86400

    # Preserve the full actionable set before focus-cohort and frequency-lane
    # filtering.  A word outside today's selected lane is still reviewed if it
    # appears on a sentence card, and therefore must count toward the density cap.
    all_actionable_due_lemma_ids = set(due_lemma_ids)

    # Filter through focus cohort — only review words in the active cohort
    from app.services.cohort_service import get_focus_cohort
    cohort = get_focus_cohort(db, at=now)
    due_lemma_ids &= cohort

    # Auto-introduce new words: reserve slots even when due queue is full
    # (gates in _reserved_intro_slots).
    intro_slots = _reserved_intro_slots(
        db, now, limit,
        sum(1 for k in all_knowledge if k.knowledge_state == "acquiring"),
    )
    undersized_slots = max(0, limit - len(due_lemma_ids))
    slots_for_intro = max(intro_slots, undersized_slots)
    auto_introduced_ids = []
    if allow_intro_mutations:
        auto_introduced_ids = _auto_introduce_words(
            db, slots_for_intro, knowledge_by_id, now,
            skip_material_gen=True,
        )
    if auto_introduced_ids:
        # Add newly introduced words to due set and tracking structures
        for lid in auto_introduced_ids:
            due_lemma_ids.add(lid)
            stability_map[lid] = 0.1  # pseudo-stability for box 1
            ulk = (
                db.query(UserLemmaKnowledge)
                .filter(UserLemmaKnowledge.lemma_id == lid)
                .first()
            )
            if ulk:
                knowledge_by_id[lid] = ulk
                all_knowledge.append(ulk)  # ensure comprehensibility gate sees them
        # Refresh cohort to include newly acquiring words
        cohort = get_focus_cohort(db, at=now)
        due_lemma_ids &= cohort
        all_actionable_due_lemma_ids.update(auto_introduced_ids)

    due_lemma_ids, main_due_ids, slow_due_ids, slow_scheduled_ids, due_frequency_ranks = _filter_due_ids_for_frequency_lanes(
        db, due_lemma_ids, knowledge_by_id, overdue_days_map, limit
    )
    # Words from a pre-read batch of pages the learner is about to read are
    # scheduled even when their frequency rank puts them in the slow lane.
    from app.services.preread_service import active_priority_ids
    preread_ids = active_priority_ids(db, now)
    preread_slow = slow_due_ids & preread_ids
    if preread_slow:
        due_lemma_ids |= preread_slow
        slow_scheduled_ids |= preread_slow

    # missed_word_recovery_v1: a word missed recently stays on the schedule on
    # its own due date whatever today's cohort or frequency lane says, until it
    # has been answered correctly in sentences again.
    from app.services.missed_word_recovery import (
        ACQUIRING_RESERVED_SLOT_FRACTION,
        MISSED_RECOVERY_SLOT_FRACTION,
        MISSED_RECOVERY_VERSION,
        filter_recovery_lane_misses,
        open_misses,
        recovery_order,
        reserved_slots,
    )
    reserved_lanes_enabled = (
        selector_policy == SELECTOR_POLICY_RECOVERY and mode == "reading"
    )
    raw_open_missed = (
        filter_recovery_lane_misses(db, open_misses(db, now), knowledge_by_id)
        if reserved_lanes_enabled
        else {}
    )
    open_missed = {
        lid: miss
        for lid, miss in raw_open_missed.items()
        if lid in all_actionable_due_lemma_ids
        and lid in knowledge_by_id
        and knowledge_by_id[lid].knowledge_state in ("known", "learning", "lapsed")
    }
    due_lemma_ids |= set(open_missed)

    # Identify struggling words: seen 3+ times, never correct. Skip words whose
    # reintro card was acknowledged within the cooldown — the /reintro-result
    # ack stamps experiment_intro_shown_at, and re-teaching the same word in
    # every one of the day's sessions is wasted exposure (up to 9 repeats in
    # 3 days observed before the cooldown, 2026-07-20).
    reintro_cooldown_cutoff = now - timedelta(hours=REINTRO_SHOWN_COOLDOWN_HOURS)
    struggling_ids: set[int] = set()
    for lid in list(due_lemma_ids):
        k = knowledge_by_id.get(lid)
        if k and (k.times_seen or 0) >= 3 and (k.times_correct or 0) == 0:
            shown_at = k.experiment_intro_shown_at
            if shown_at is not None:
                if shown_at.tzinfo is None:
                    shown_at = shown_at.replace(tzinfo=timezone.utc)
                if shown_at > reintro_cooldown_cutoff:
                    continue
            struggling_ids.add(lid)

    # Keep struggling words in due_lemma_ids so they get sentences through
    # normal greedy selection + acquisition repetition (MIN_ACQUISITION_EXPOSURES).
    # They also get reintro cards below for re-teaching.

    total_due = len(due_lemma_ids)

    # Fallback: if nothing is due, pull in "almost due" FSRS words
    # (closest to their due date) so the learner always has something to review.
    if not due_lemma_ids and not struggling_ids:
        import logging
        logger = logging.getLogger(__name__)
        almost_due: list[tuple[int, datetime]] = []
        for k in all_knowledge:
            if k.knowledge_state in ("known", "learning", "lapsed") and k.fsrs_card_json:
                due_dt = _get_due_dt(k)
                if due_dt:
                    almost_due.append((k.lemma_id, due_dt))
            elif k.knowledge_state == "acquiring" and k.acquisition_next_due:
                acq_due = k.acquisition_next_due
                if acq_due.tzinfo is None:
                    acq_due = acq_due.replace(tzinfo=timezone.utc)
                almost_due.append((k.lemma_id, acq_due))
        almost_due.sort(key=lambda x: x[1])
        # Take extra candidates before cohort filtering (cohort may exclude many)
        preview_ids = [lid for lid, _ in almost_due[:limit * 3]]
        if preview_ids:
            due_lemma_ids = set(preview_ids) & cohort
            all_actionable_due_lemma_ids.update(due_lemma_ids)
            for lid in due_lemma_ids:
                if lid not in stability_map:
                    k = knowledge_by_id.get(lid)
                    if k:
                        stability_map[lid] = _get_stability(k) if k.fsrs_card_json else 0.1
            due_frequency_ranks = effective_frequency_ranks(db, due_lemma_ids)
            logger.info(f"No due words — previewing {len(due_lemma_ids)} almost-due words")
        if not due_lemma_ids:
            return {
                "session_id": session_id,
                "items": [],
                "total_due_words": 0,
                "covered_due_words": 0,
                "reintro_cards": [],
            }

    # Build reintro cards for struggling words (limit 3 per session)
    reintro_cards = (
        _build_reintro_cards(
            db,
            struggling_ids,
            limit=3,
            trigger_background_enrichment=allow_intro_mutations,
        )
        if struggling_ids
        else []
    )

    if not due_lemma_ids:
        return {
            "session_id": session_id,
            "items": [],
            "total_due_words": total_due,
            "covered_due_words": 0,
            "reintro_cards": reintro_cards,
            "experiment_intro_cards": [],
        }

    history_risk_scores = (
        _history_lapse_risk_scores(
            db,
            due_lemma_ids,
            knowledge_by_id,
            stability_map,
            overdue_days_map,
            now,
        )
        if low_energy_maintenance_enabled()
        else {}
    )

    # 2. Fetch candidate sentences containing at least one due word
    sentence_words = (
        db.query(SentenceWord)
        .filter(SentenceWord.lemma_id.in_(due_lemma_ids))
        .all()
    )

    sentence_ids_with_due = {sw.sentence_id for sw in sentence_words}
    if exclude_sentence_ids:
        sentence_ids_with_due -= exclude_sentence_ids
    if not sentence_ids_with_due:
        return _with_fallbacks(
            db, session_id, due_lemma_ids, stability_map, total_due, [], limit,
            reintro_cards=reintro_cards,
            knowledge_by_id=knowledge_by_id,
            all_knowledge=all_knowledge,
            mode=mode,
            allow_intro_mutations=allow_intro_mutations,
            selector_policy=selector_policy,
        )

    # Use mode-specific comprehension columns for recency filter
    if mode == "listening":
        comp_col = Sentence.last_listening_comprehension
        shown_col = Sentence.last_listening_shown_at
    else:
        comp_col = Sentence.last_reading_comprehension
        shown_col = Sentence.last_reading_shown_at

    sentences = (
        db.query(Sentence)
        .filter(
            Sentence.id.in_(sentence_ids_with_due),
            reviewable_sentence_clauses(),
            _sentence_review_queue_source_clause(),
            _never_understood_in_mode_clause(mode),
            or_(
                shown_col.is_(None),
                (comp_col == "partial") & (shown_col < cutoff_partial),
                (comp_col == "no_idea") & (shown_col < cutoff_no_idea),
                (comp_col.is_(None)) & (shown_col < cutoff_unrated),
            ),
        )
        .all()
    )

    # Rescue pass: a recently failed sentence may be useful when it is the only
    # test for a due word. Never rescue an understood sentence: that used to
    # bypass the recency rule and made "Know all" sentences recur every day.
    fresh_sent_ids = {s.id for s in sentences}
    words_with_fresh = {
        sw.lemma_id for sw in sentence_words
        if sw.sentence_id in fresh_sent_ids and sw.lemma_id in due_lemma_ids
    }
    words_needing_rescue = due_lemma_ids - words_with_fresh
    rescue_sentence_ids: set[int] = set()

    if words_needing_rescue:
        rescue_sw_rows = [
            sw for sw in sentence_words
            if sw.lemma_id in words_needing_rescue
            and sw.sentence_id not in fresh_sent_ids
        ]
        potential_rescue_ids = {sw.sentence_id for sw in rescue_sw_rows}
        if potential_rescue_ids:
            rescue_sents = (
                db.query(Sentence)
                .filter(
                    Sentence.id.in_(potential_rescue_ids),
                    reviewable_sentence_clauses(),
                    _sentence_review_queue_source_clause(),
                    _never_understood_in_mode_clause(mode),
                    comp_col.in_(("partial", "no_idea")),
                )
                .all()
            )
            if rescue_sents:
                rescue_sentence_ids = {s.id for s in rescue_sents}
                sentences.extend(rescue_sents)

    if not sentences:
        return _with_fallbacks(
            db, session_id, due_lemma_ids, stability_map, total_due, [], limit,
            reintro_cards=reintro_cards,
            knowledge_by_id=knowledge_by_id,
            all_knowledge=all_knowledge,
            mode=mode,
            allow_intro_mutations=allow_intro_mutations,
            selector_policy=selector_policy,
        )

    # Generated passage cards are authored as a unit. Some connector sentences
    # may not contain a due word, but they are still part of the reading object.
    # Once one sentence from a generated passage is reviewable for due FSRS
    # maintenance, load its active sibling rows so the card can render the full
    # coherent passage instead of only the due-bearing fragments.
    passage_story_ids = {
        s.story_id for s in sentences
        if mode == "reading" and s.source == "passage" and s.story_id
    }
    if passage_story_ids:
        existing_ids = {s.id for s in sentences}
        passage_siblings = (
            db.query(Sentence)
            .filter(
                Sentence.story_id.in_(passage_story_ids),
                Sentence.source == "passage",
                reviewable_sentence_clauses(),
                _never_understood_in_mode_clause(mode),
            )
            .all()
        )
        sentences.extend(s for s in passage_siblings if s.id not in existing_ids)

    sentence_map: dict[int, Sentence] = {s.id: s for s in sentences}

    # Load all sentence words for these sentences
    all_sw = (
        db.query(SentenceWord)
        .filter(SentenceWord.sentence_id.in_(sentence_map.keys()))
        .order_by(SentenceWord.sentence_id, SentenceWord.position)
        .all()
    )

    # Note: in-session lemma_id backfill was removed when the runtime
    # `not_has_unmapped_words()` gate started filtering sentences with any
    # NULL lemma_id at the SQL layer. Periodic remap now happens via
    # `scripts/update_material.py` step 0b (`fix_null_lemma_ids`).

    sw_by_sentence: dict[int, list[SentenceWord]] = {}
    for sw in all_sw:
        sw_by_sentence.setdefault(sw.sentence_id, []).append(sw)

    # Load lemma info
    all_lemma_ids = {sw.lemma_id for sw in all_sw if sw.lemma_id}
    all_lemma_ids |= due_lemma_ids
    lemmas = db.query(Lemma).options(joinedload(Lemma.root)).filter(Lemma.lemma_id.in_(all_lemma_ids)).all() if all_lemma_ids else []
    lemma_map = {l.lemma_id: l for l in lemmas}

    # Build variant→canonical map so sentences with variant forms cover canonical due words
    # Follow multi-hop chains (A→B→C → A maps to C)
    variant_to_canonical: dict[int, int] = {}
    for l in lemmas:
        if l.canonical_lemma_id:
            variant_to_canonical[l.lemma_id] = l.canonical_lemma_id
    changed = True
    while changed:
        changed = False
        missing_ids = set()
        for vid, cid in list(variant_to_canonical.items()):
            canon = lemma_map.get(cid)
            if canon and canon.canonical_lemma_id:
                variant_to_canonical[vid] = canon.canonical_lemma_id
                missing_ids.add(canon.canonical_lemma_id)
                changed = True
        for mid in missing_ids - set(lemma_map.keys()):
            lo = db.query(Lemma).filter(Lemma.lemma_id == mid).first()
            if lo:
                lemma_map[lo.lemma_id] = lo

    knowledge_map = {k.lemma_id: k for k in all_knowledge}
    # The exact-form pilot tests visual recognition in ordinary reading cards.
    # Listening cards hide the written form during retrieval and would measure
    # a different skill, so they remain outside both delivery and outcomes.
    exact_surface_treatments = (
        active_treatment_episodes(knowledge_map, now)
        if mode == "reading"
        else {}
    )
    form_recovery_episodes = (
        {
            lemma_id: episodes
            for lemma_id, knowledge in knowledge_map.items()
            if (episodes := open_form_recovery_episodes(knowledge))
        }
        if mode == "reading"
        else {}
    )

    # Load grammar exposure for grammar_fit scoring
    from app.services.grammar_service import compute_comfort
    grammar_exposure_map: dict[str, dict] = {}
    gram_exposures = (
        db.query(UserGrammarExposure)
        .join(GrammarFeature)
        .all()
    )
    for exp in gram_exposures:
        grammar_exposure_map[exp.feature.feature_key] = {
            "comfort": compute_comfort(exp.times_seen, exp.times_correct, exp.last_seen_at),
            "introduced": exp.introduced_at is not None,
        }

    # Pre-compute grammar features per sentence from SentenceGrammarFeature + lemma tags
    sentence_grammar_cache: dict[int, list[str]] = {}
    if sentence_map:
        sgf_rows = (
            db.query(SentenceGrammarFeature.sentence_id, GrammarFeature.feature_key)
            .join(GrammarFeature)
            .filter(SentenceGrammarFeature.sentence_id.in_(sentence_map.keys()))
            .all()
        )
        for sid, fk in sgf_rows:
            sentence_grammar_cache.setdefault(sid, []).append(fk)

    # For listening mode, pre-compute which words are "listening-ready":
    # at least one positive review AND (no negatives OR last review positive)
    listening_ready: set[int] = set()
    if mode == "listening":
        non_due_ids = all_lemma_ids - due_lemma_ids
        if non_due_ids:
            from sqlalchemy import func as sa_func
            max_ids = (
                db.query(ReviewLog.lemma_id, sa_func.max(ReviewLog.id).label("max_id"))
                .filter(ReviewLog.lemma_id.in_(non_due_ids))
                .group_by(ReviewLog.lemma_id)
                .subquery()
            )
            last_reviews = (
                db.query(ReviewLog.lemma_id, ReviewLog.rating)
                .join(max_ids, ReviewLog.id == max_ids.c.max_id)
                .all()
            )
            last_rating_map = {r.lemma_id: r.rating for r in last_reviews}
            for lid in non_due_ids:
                k = knowledge_map.get(lid)
                if not k:
                    continue
                if (k.times_correct or 0) < 1:
                    continue
                last_r = last_rating_map.get(lid)
                if last_r is not None and last_r >= 3:
                    listening_ready.add(lid)

    # Pre-compute acquiring words that need a score boost to compete with
    # multi-word FSRS sentences in the greedy selection.
    # Two categories: (1) never reviewed (times_seen == 0), and (2) zero-accuracy
    # words (seen but never correct) — these fall through the cracks when they
    # lose the times_seen==0 boost after their first failed review.
    boosted_acquiring_ids: set[int] = set()
    lapsed_lemma_ids: set[int] = set()
    for lid in due_lemma_ids:
        k = knowledge_by_id.get(lid)
        if k and k.knowledge_state == "acquiring":
            if (k.times_seen or 0) == 0:
                boosted_acquiring_ids.add(lid)
            elif (k.times_correct or 0) == 0:
                boosted_acquiring_ids.add(lid)
        elif k and k.knowledge_state == "lapsed":
            lapsed_lemma_ids.add(lid)
    if boosted_acquiring_ids:
        logger.info(f"Boosted acquiring words due: {len(boosted_acquiring_ids)}")
    if lapsed_lemma_ids:
        logger.info(f"Lapsed words due (boosted for re-exposure): {len(lapsed_lemma_ids)}")
    recovery_policy_enabled = selector_policy == SELECTOR_POLICY_RECOVERY
    established_lapse_evidence = (
        _established_lapse_evidence(db, lapsed_lemma_ids, now)
        if recovery_policy_enabled
        else {}
    )
    if established_lapse_evidence:
        logger.info(
            "Established lapsed words eligible for recovery lane: %s",
            len(established_lapse_evidence),
        )

    # Build candidates
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    candidates: list[SentenceCandidate] = []
    for sent in sentences:
        sws = sw_by_sentence.get(sent.id, [])
        due_covered: set[int] = set()
        actionable_due_present: set[int] = set()
        exact_surface_lemma_ids: set[int] = set()
        form_recovery_matches: dict[int, dict] = {}
        word_metas: list[WordMeta] = []
        scaffold_stabilities: list[float] = []

        for sw in sws:
            lemma = lemma_map.get(sw.lemma_id) if sw.lemma_id else None
            is_name = bool(lemma and lemma.word_category == "proper_name")
            # Resolve variant→canonical for scheduling purposes
            effective_id = variant_to_canonical.get(sw.lemma_id, sw.lemma_id) if sw.lemma_id else None
            stab = stability_map.get(effective_id, 0.0) if effective_id else None
            # Check both canonical and original ID — a variant word that is due
            # must match its own sentences, not just its canonical's
            is_due = (
                not is_name
                and (
                    effective_id in due_lemma_ids
                    or (sw.lemma_id is not None and sw.lemma_id in due_lemma_ids)
                )
            ) if effective_id else False

            episode = exact_surface_treatments.get(effective_id) if effective_id else None
            if (
                episode
                and is_due
                and sent.source != "passage"
                and sent.id not in set(episode.get("trigger_sentence_ids") or [])
                and normalize_surface_form(sw.surface_form) == episode.get("surface_key")
            ):
                exact_surface_lemma_ids.add(effective_id)

            if effective_id and sent.source != "passage":
                normalized_surface = normalize_surface_form(sw.surface_form)
                candidate_family = None
                for recovery_episode in form_recovery_episodes.get(effective_id, []):
                    trigger_sentence_ids = {
                        trigger.get("sentence_id")
                        for trigger in recovery_episode.get("triggers") or []
                    }
                    if sent.id in trigger_sentence_ids:
                        continue
                    exact_match = (
                        normalized_surface
                        == recovery_episode.get("normalized_surface")
                    )
                    if not exact_match and recovery_episode.get("family_key"):
                        if candidate_family is None:
                            candidate_family = form_family(
                                sw.surface_form,
                                lemma_map.get(effective_id),
                            )
                        family_match = bool(
                            candidate_family
                            and candidate_family.get("family_key")
                            == recovery_episode.get("family_key")
                        )
                    else:
                        family_match = False
                    if exact_match or family_match:
                        existing = form_recovery_matches.get(effective_id)
                        # Prefer the exact surface over a family-only bridge.
                        if existing is None or exact_match:
                            form_recovery_matches[effective_id] = {
                                "episode": recovery_episode,
                                "exact": exact_match,
                            }
                        if exact_match:
                            break

            k_state = "new"
            is_fresh_today = False
            if effective_id:
                k = knowledge_map.get(effective_id)
                if k:
                    k_state = k.knowledge_state or "new"
                    if k_state == "acquiring" and (k.times_correct or 0) == 0:
                        started = k.acquisition_started_at
                        if started:
                            if started.tzinfo is None:
                                started = started.replace(tzinfo=timezone.utc)
                            if started >= today_start:
                                is_fresh_today = True

            bare = strip_diacritics(sw.surface_form)
            is_func = (
                is_function_word_lemma(
                    lemma.lemma_ar_bare, lemma.function_word_override
                )
                if lemma
                else _is_function_word(bare)
            )
            gloss = lemma.gloss_en if lemma else FUNCTION_WORD_GLOSSES.get(bare)
            if not gloss:
                bare_norm = normalize_alef(strip_tatweel(bare))
                gloss = FUNCTION_WORD_GLOSSES.get(bare_norm)
            if not gloss and sw.lemma_id and not is_name:
                logger.warning(f"Word '{sw.surface_form}' (lemma_id={sw.lemma_id}) has no gloss in sentence {sw.sentence_id}")
            wm = WordMeta(
                sentence_word_id=sw.id,
                sentence_id=sw.sentence_id,
                position=sw.position,
                lemma_id=sw.lemma_id,  # original lemma for display/lookup (effective_id used only for scheduling)
                surface_form=sw.surface_form,
                gloss_en=gloss,
                stability=stab,
                is_due=is_due,
                is_function_word=is_func,
                is_proper_name=is_name,
                knowledge_state=k_state,
                is_fresh_today=is_fresh_today,
            )
            word_metas.append(wm)

            if effective_id and is_due and not is_name:
                due_covered.add(effective_id)
                # Also track the original variant ID if different
                if sw.lemma_id and sw.lemma_id in due_lemma_ids:
                    due_covered.add(sw.lemma_id)
            elif effective_id and stab is not None:
                scaffold_stabilities.append(stab)

            if (
                effective_id
                and not is_name
                and (
                    effective_id in all_actionable_due_lemma_ids
                    or sw.lemma_id in all_actionable_due_lemma_ids
                )
            ):
                actionable_due_present.add(effective_id)

        # Outcome recording requires one unambiguous surface key for the tested
        # lemma. Do not reserve a sentence that also contains a different form
        # of that lemma: it could be selected but could not yield a clean pilot
        # observation.
        for lemma_id in tuple(exact_surface_lemma_ids):
            episode = exact_surface_treatments.get(lemma_id) or {}
            sentence_form_keys = {
                normalize_surface_form(sw.surface_form)
                for sw in sws
                if variant_to_canonical.get(sw.lemma_id, sw.lemma_id) == lemma_id
            }
            if sentence_form_keys != {episode.get("surface_key")}:
                exact_surface_lemma_ids.discard(lemma_id)

        is_passage_context = (
            mode == "reading"
            and sent.source == "passage"
            and sent.story_id in passage_story_ids
        )
        if not due_covered and not is_passage_context:
            continue

        # Dense sentence cards create a disproportionate number of multi-word
        # failures and take much longer to finish. Passage cards are already
        # excluded from this experiment; ordinary cards have a strict delivery
        # cap so the learner never receives a 5+-obligation pile-up.
        if actionable_due_present and not _within_due_density_cap(actionable_due_present):
            continue

        quality_multiplier = _quality_multiplier_for_sentence(sent)
        if quality_multiplier <= 0:
            continue

        # Comprehensibility gate: skip sentences where <THRESHOLD of scaffold words are known.
        # `is_fresh_today` words (promoted today, no successful review yet) count as unknown
        # so a sentence stuffed with just-promoted words doesn't read as comprehensible.
        scaffold = [w for w in word_metas if not w.is_function_word and not w.is_due and not w.is_proper_name]
        total_scaffold = len(scaffold)
        known_scaffold = sum(
            1 for w in scaffold
            if w.knowledge_state in ("known", "learning", "lapsed", "acquiring") and not w.is_fresh_today
        )
        if total_scaffold > 0 and known_scaffold / total_scaffold < COMPREHENSIBILITY_THRESHOLD:
            continue

        # Unknown density cap: reject sentences with too many unknown non-target words.
        unknown_scaffold = total_scaffold - known_scaffold
        if unknown_scaffold > MAX_UNKNOWN_SCAFFOLD:
            continue

        if _book_sentence_blocked_for_acquiring(sent, word_metas):
            continue

        # Listening mode: skip if any non-function, non-due word isn't listening-ready
        if mode == "listening":
            scaffold_ids = [w.lemma_id for w in word_metas
                            if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name]
            if any(lid not in listening_ready for lid in scaffold_ids):
                continue

        if not due_covered:
            candidates.append(SentenceCandidate(
                sentence_id=sent.id,
                sentence=sent,
                words_meta=word_metas,
                due_words_covered=set(),
                actionable_due_words_present=actionable_due_present,
                score=0.0,
            ))
            continue

        weakest = min(stability_map.get(lid, 0.0) for lid in due_covered)
        dmq = _difficulty_match_quality(weakest, scaffold_stabilities)

        # Grammar fit: derive features from cache or lemma tags
        sent_grammar = sentence_grammar_cache.get(sent.id)
        if sent_grammar is None:
            feat_keys: set[str] = set()
            for sw in sws:
                if sw.lemma_id:
                    lem = lemma_map.get(sw.lemma_id)
                    if lem and lem.grammar_features_json:
                        feats = parse_json_column(lem.grammar_features_json, default=[])
                        if isinstance(feats, list):
                            feat_keys.update(feats)
            sent_grammar = list(feat_keys)
            sentence_grammar_cache[sent.id] = sent_grammar

        gfit = _grammar_fit(sent_grammar, grammar_exposure_map)
        diversity = 1.0 / (1.0 + (sent.times_shown or 0))
        freshness = _scaffold_freshness(word_metas, knowledge_map)
        freshness = _relax_due_dense_penalty(freshness, len(due_covered))
        source_bonus = _source_bonus_for_sentence(sent)
        # Rescue sentences (recently shown but only option for a due word) get a
        # penalty so fresh sentences are preferred, but they still participate.
        rescue_penalty = 0.3 if sent.id in rescue_sentence_ids else 1.0
        # Boost sentences targeting never-reviewed acquiring words so they can
        # compete with multi-word FSRS sentences in the greedy selection.
        nr_boost = NEVER_REVIEWED_BOOST if (due_covered & boosted_acquiring_ids) else 1.0
        lapsed_boost = LAPSED_BOOST if (due_covered & lapsed_lemma_ids) else 1.0
        preread_boost = PREREAD_BOOST if (due_covered & preread_ids) else 1.0
        overdue_boost = _overdue_escalation(due_covered, overdue_days_map)
        frequency_boost = frequency_priority_multiplier(due_covered, due_frequency_ranks)
        history_risk_boost = _history_risk_multiplier(
            due_covered,
            history_risk_scores,
        )
        score = (
            (len(due_covered) ** 1.5)
            * dmq
            * gfit
            * diversity
            * freshness
            * source_bonus
            * quality_multiplier
            * rescue_penalty
            * nr_boost
            * lapsed_boost
            * preread_boost
            * overdue_boost
            * frequency_boost
            * history_risk_boost
        )

        candidates.append(SentenceCandidate(
            sentence_id=sent.id,
            sentence=sent,
            words_meta=word_metas,
            due_words_covered=due_covered,
            actionable_due_words_present=actionable_due_present,
            score=score,
            score_components={
                "due_coverage": len(due_covered),
                "actionable_due_words_present": len(actionable_due_present),
                "history_risk_boost": round(history_risk_boost, 2),
                "max_history_lapse_risk": round(
                    max(
                        (history_risk_scores.get(x, 0.0) for x in due_covered),
                        default=0.0,
                    ),
                    4,
                ),
                "due_density_cap": (
                    MAX_DUE_WORDS_PER_SENTENCE_CARD
                    if low_energy_maintenance_enabled()
                    else None
                ),
            },
            exact_surface_lemma_ids=exact_surface_lemma_ids,
            form_recovery_matches=form_recovery_matches,
        ))

    # 3. Greedy set cover with within-session scaffold diversity
    selected: list[SentenceCandidate] = []
    remaining_due = set(due_lemma_ids)
    session_scaffold_counts: dict[int, int] = {}

    # Corrective form recovery gets at most one representation preference. The
    # candidate already covers ordinary due work and passed all normal gates;
    # the recovering lemma may be collateral and never becomes due itself.
    recovery_options: list[
        tuple[int, str, float, int, int, SentenceCandidate]
    ] = []
    recovery_opening_due_ids = set(sorted(
        due_lemma_ids,
        key=lambda lid: _due_priority_sort_key(
            lid,
            due_frequency_ranks,
            overdue_days_map,
            history_risk_scores,
        ),
    )[:min(OLDEST_DUE_FIRST_BLOCK, limit)])
    for candidate in candidates:
        if not (candidate.due_words_covered & recovery_opening_due_ids):
            continue
        for lemma_id, match in candidate.form_recovery_matches.items():
            episode = match.get("episode") or {}
            recovery_options.append((
                0 if match.get("exact") else 1,
                str(episode.get("opened_at") or ""),
                -candidate.score,
                candidate.sentence_id,
                lemma_id,
                candidate,
            ))
    recovery_options.sort(key=lambda row: row[:5])
    reserved_recovery_slots = 0
    for match_rank, _, _, _, lemma_id, candidate in recovery_options:
        if (
            reserved_recovery_slots >= FORM_RECOVERY_MAX_SLOTS_PER_SESSION
            or len(selected) >= limit
        ):
            break
        if candidate not in candidates or not (
            candidate.due_words_covered & remaining_due
        ):
            continue
        candidate.selection_reason = "form_recovery_v1"
        candidate.selection_order = len(selected) + 1
        candidate.score_components = dict(candidate.score_components)
        candidate.score_components.update({
            "form_recovery_v1": True,
            "form_recovery_match": "exact" if match_rank == 0 else "family",
            "form_recovery_collateral": lemma_id not in candidate.due_words_covered,
        })
        selected.append(candidate)
        reserved_recovery_slots += 1
        candidates.remove(candidate)
        remaining_due -= candidate.due_words_covered
        for word in candidate.words_meta:
            if (
                word.lemma_id
                and not word.is_due
                and not word.is_function_word
                and not word.is_proper_name
            ):
                session_scaffold_counts[word.lemma_id] = (
                    session_scaffold_counts.get(word.lemma_id, 0) + 1
                )

    matched_recovery_ids = {
        lemma_id
        for candidate in candidates + selected
        for lemma_id in candidate.form_recovery_matches
    }
    missing_recovery_ids = set(form_recovery_episodes) - matched_recovery_ids
    if missing_recovery_ids:
        logger.info(
            "Form recovery inventory gap for %s open canonicals",
            len(missing_recovery_ids),
        )
        if log_events:
            log_interaction(
                event="form_recovery_inventory_gap",
                lemma_ids=sorted(missing_recovery_ids),
                open_lemma_count=len(missing_recovery_ids),
            )

    # Reserve at most one ordinary due-card slot for the treatment arm. This
    # changes representation, not workload: the lemma was already due and the
    # sentence passed every normal mapping, quality, recency, density, and
    # comprehensibility gate above.
    treatment_options: list[tuple[str, float, int, int, SentenceCandidate]] = []
    for candidate in candidates:
        for lemma_id in candidate.exact_surface_lemma_ids:
            episode = exact_surface_treatments.get(lemma_id) or {}
            treatment_options.append((
                str(episode.get("triggered_at") or ""),
                -candidate.score,
                candidate.sentence_id,
                lemma_id,
                candidate,
            ))
    treatment_options.sort(key=lambda row: row[:4])
    reserved_treatment_slots = 0
    for _, _, _, lemma_id, candidate in treatment_options:
        if (
            reserved_treatment_slots >= EXACT_SURFACE_MAX_SLOTS_PER_SESSION
            or len(selected) >= limit
        ):
            break
        if candidate not in candidates or lemma_id not in remaining_due:
            continue
        candidate.primary_override_lemma_id = lemma_id
        candidate.selection_reason = "exact_surface_v1"
        candidate.selection_order = len(selected) + 1
        candidate.score_components = dict(candidate.score_components)
        candidate.score_components["exact_surface_v1"] = True
        selected.append(candidate)
        reserved_treatment_slots += 1
        candidates.remove(candidate)
        remaining_due -= candidate.due_words_covered
        for word in candidate.words_meta:
            if word.lemma_id and not word.is_due and not word.is_function_word and not word.is_proper_name:
                session_scaffold_counts[word.lemma_id] = session_scaffold_counts.get(word.lemma_id, 0) + 1

    # A named A/B confusion gets one workload-neutral retrieval opportunity in
    # a different context that excludes the competing lemma. This first phase
    # uses existing verified short sentences; it does not manufacture a longer
    # passage or add a card. The 14-day checkpoint will decide whether richer
    # two-sentence generation is warranted.
    confusion_pairs = (
        _recent_named_confusion_pairs(
            db,
            due_lemma_ids,
            variant_to_canonical,
            now,
        )
        if low_energy_maintenance_enabled() and mode == "reading"
        else []
    )
    confusion_options: list[tuple[datetime, float, int, dict, SentenceCandidate]] = []
    for pair in confusion_pairs:
        target_id = pair["target_lemma_id"]
        confusor_id = pair["confusor_lemma_id"]
        for candidate in candidates:
            if (
                target_id not in candidate.due_words_covered
                or candidate.sentence_id == pair["trigger_sentence_id"]
                or _candidate_has_cold_content(
                    candidate,
                    canonical_by_id=variant_to_canonical,
                )
                or confusor_id in _candidate_effective_lemma_ids(
                    candidate,
                    variant_to_canonical,
                )
            ):
                continue
            confusion_options.append((
                pair["captured_at"],
                -candidate.score,
                candidate.sentence_id,
                pair,
                candidate,
            ))
    # Spend the single rescue slot on the newest named confusion. Within that
    # pair, prefer the strongest existing candidate and then a stable ID tie-break.
    confusion_options.sort(
        key=lambda row: (-row[0].timestamp(), row[1], row[2])
    )
    reserved_confusion_slots = 0
    for _, _, _, pair, candidate in confusion_options:
        target_id = pair["target_lemma_id"]
        if (
            reserved_confusion_slots >= CONFUSION_CONTEXT_MAX_SLOTS_PER_SESSION
            or len(selected) >= limit
        ):
            break
        if candidate not in candidates or target_id not in remaining_due:
            continue
        if _is_near_duplicate_candidate(candidate, selected):
            continue
        candidate.primary_override_lemma_id = target_id
        candidate.selection_reason = "confusion_context_rescue_v1"
        candidate.selection_order = len(selected) + 1
        candidate.score_components = dict(candidate.score_components)
        candidate.score_components.update({
            "confusion_context_rescue_v1": True,
            "confusion_capture_id": pair["capture_id"],
            "confused_lemma_id": target_id,
            "confusor_lemma_id": pair["confusor_lemma_id"],
            "confusion_age_days": round(
                (now - pair["captured_at"]).total_seconds() / 86400,
                3,
            ),
            "different_trigger_sentence": True,
            "confusor_absent": True,
        })
        selected.append(candidate)
        reserved_confusion_slots += 1
        candidates.remove(candidate)
        remaining_due -= candidate.due_words_covered
        for word in candidate.words_meta:
            if (
                word.lemma_id
                and not word.is_due
                and not word.is_function_word
                and not word.is_proper_name
            ):
                session_scaffold_counts[word.lemma_id] = (
                    session_scaffold_counts.get(word.lemma_id, 0) + 1
                )

    def _reserve_cards(
        ordered_ids: list[int],
        max_cards: int,
        reason: str,
        already: int = 0,
    ) -> int:
        """Give ordered due words a base card each before the dense greedy pass."""
        lane_ids = set(ordered_ids)
        used = already
        for lemma_id in ordered_ids:
            if used >= max_cards or len(selected) >= limit:
                break
            if lemma_id not in remaining_due:
                continue
            options = [
                c for c in candidates
                if lemma_id in c.due_words_covered
                and not _is_near_duplicate_candidate(c, selected)
            ]
            if not options:
                continue
            best = max(
                options,
                key=lambda c: (
                    (c.sentence.times_shown or 0) == 0,
                    len(c.due_words_covered & lane_ids & remaining_due),
                    c.score,
                    -c.sentence_id,
                ),
            )
            best.selection_reason = reason
            best.selection_order = len(selected) + 1
            best.score_components = dict(best.score_components)
            best.score_components[reason] = True
            selected.append(best)
            used += 1
            candidates.remove(best)
            remaining_due.difference_update(best.due_words_covered)
            for word in best.words_meta:
                if (
                    word.lemma_id
                    and not word.is_due
                    and not word.is_function_word
                    and not word.is_proper_name
                ):
                    session_scaffold_counts[word.lemma_id] = (
                        session_scaffold_counts.get(word.lemma_id, 0) + 1
                    )
        return used - already

    # fragment_followup_v1: for half the open misses the scheduled follow-up is
    # a short phrase instead of a sentence card. A phrase takes one of the
    # lane's slots and one base card off the session; the last required
    # success always stays a full sentence.
    missed_lane_slots = reserved_slots(limit, MISSED_RECOVERY_SLOT_FRACTION)
    followup_fragments: list[dict] = []
    if open_missed:
        from app.services.word_fragments import (
            PHRASE_ARM,
            followup_arm,
            fragment_payload,
            fragment_retest_enabled,
            pick_fragment,
            recent_followup_exists,
        )

        if fragment_retest_enabled():
            from app.services.confusion_learning import named_mixups_since

            # A miss with a named mix-up gets no word card: the pair practice takes over.
            mixed_up = named_mixups_since(db, {lid: m.missed_at for lid, m in open_missed.items()})
            for lemma_id in recovery_order(open_missed):
                if len(followup_fragments) >= missed_lane_slots or limit <= 1:
                    break
                miss = open_missed[lemma_id]
                if (
                    lemma_id not in remaining_due
                    or miss.remaining < 2
                    or lemma_id in mixed_up
                    or followup_arm(lemma_id, miss.missed_at) != PHRASE_ARM
                    or recent_followup_exists(db, lemma_id, now)
                ):
                    continue
                fragment = pick_fragment(db, lemma_id)
                if fragment is None:
                    continue
                # The phone downloads queues ahead of time; the miss time lets it
                # drop this card once a later phrase for the word has been answered.
                followup_fragments.append({
                    "lemma_id": lemma_id,
                    "fragment": {
                        **fragment_payload(fragment),
                        "missed_at": miss.missed_at.isoformat(),
                    },
                })
                remaining_due.discard(lemma_id)
                limit -= 1

    # Dense due-word cards score with coverage ** 1.5 and would otherwise take
    # every base slot while their stock lasts. Reserve a share for open misses
    # and for words still being learned; the reserved cards are ordinary
    # candidates that passed every gate above.
    missed_recovery_cards = _reserve_cards(
        [lid for lid in recovery_order(open_missed)],
        missed_lane_slots - len(followup_fragments),
        MISSED_RECOVERY_VERSION,
    )
    acquiring_due_order = sorted(
        (
            lid for lid in remaining_due
            if knowledge_by_id.get(lid) is not None
            and knowledge_by_id[lid].knowledge_state == "acquiring"
        ),
        key=lambda lid: (-overdue_days_map.get(lid, 0.0), lid),
    )
    acquiring_due_order = interleave_frequent(db, acquiring_due_order)
    acquiring_cards_already = sum(
        1 for c in selected
        if _candidate_due_acquiring_ids(c, c.due_words_covered, knowledge_by_id)
    )
    acquiring_reserved_cards = (
        _reserve_cards(
            acquiring_due_order,
            reserved_slots(limit, ACQUIRING_RESERVED_SLOT_FRACTION),
            "acquiring_reserved_v1",
            already=acquiring_cards_already,
        )
        if reserved_lanes_enabled
        else 0
    )
    if missed_recovery_cards or acquiring_reserved_cards:
        logger.info(
            "Reserved cards: open misses %s of %s due, acquiring %s",
            missed_recovery_cards, len(open_missed), acquiring_reserved_cards,
        )

    if mode == "reading":
        max_passage_cards = PASSAGE_MAX_CARDS_PER_SESSION if limit >= 12 else 1
        passage_seeds = _best_generated_passage_seeds(
            candidates,
            knowledge_by_id,
            max_groups=max_passage_cards,
        )
        for passage_index, passage_seed in enumerate(passage_seeds, start=1):
            if len(selected) + len(passage_seed) > limit:
                break
            for cand in passage_seed:
                cand.selection_reason = "generated_passage_seed"
                cand.selection_order = len(selected) + 1
                cand.score_components = dict(cand.score_components)
                cand.score_components.update({
                    "passage_seed_index": passage_index,
                    "passage_experiment_aggressive": True,
                })
                selected.append(cand)
                remaining_due -= cand.due_words_covered
                if cand in candidates:
                    candidates.remove(cand)
                for w in cand.words_meta:
                    if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name:
                        session_scaffold_counts[w.lemma_id] = session_scaffold_counts.get(w.lemma_id, 0) + 1

    priority_due_ids = sorted(
        due_lemma_ids,
        key=lambda lid: _due_priority_sort_key(
            lid,
            due_frequency_ranks,
            overdue_days_map,
            history_risk_scores,
        ),
    )
    opening_quota = min(OLDEST_DUE_FIRST_BLOCK, limit)
    if selector_policy in {
        SELECTOR_POLICY_S0,
        SELECTOR_POLICY_RECOVERY,
    }:
        # Historical behavior: inspect only the first N obligations. If one is
        # unserviceable or vetoed, its opening slot is silently left unfilled.
        priority_due_ids = priority_due_ids[:opening_quota]
    elif selector_policy == SELECTOR_POLICY_S1B:
        opening_quota = min(S1B_BASE_OPENING_CARDS, limit)
    maximum_opening_cards = (
        min(S1B_MAX_OPENING_CARDS, limit)
        if selector_policy == SELECTOR_POLICY_S1B
        else opening_quota
    )
    opening_cards_selected = 0
    for lid in priority_due_ids:
        if len(selected) >= limit:
            break
        if (
            selector_policy in {
                SELECTOR_POLICY_S1,
                SELECTOR_POLICY_S1B,
            }
            and (
                opening_cards_selected >= maximum_opening_cards
                or len(selected) >= limit
            )
        ):
            break
        if lid not in remaining_due:
            continue
        options = [c for c in candidates if lid in c.due_words_covered]
        for cand in options:
            overlap = cand.due_words_covered & remaining_due
            if not overlap:
                cand.score = 0.0
                continue
            weakest = min(stability_map.get(ol, 0.0) for ol in overlap)
            scaffold_stabs = [
                w.stability for w in cand.words_meta
                if w.lemma_id and not w.is_due and w.stability is not None
            ]
            dmq = _difficulty_match_quality(weakest, scaffold_stabs)
            gfit = _grammar_fit(sentence_grammar_cache.get(cand.sentence_id, []), grammar_exposure_map)
            diversity = 1.0 / (1.0 + (cand.sentence.times_shown or 0))
            freshness = _scaffold_freshness(cand.words_meta, knowledge_map)
            freshness = _relax_due_dense_penalty(freshness, len(overlap))
            source_bonus = _source_bonus_for_sentence(cand.sentence)
            quality_multiplier = _quality_multiplier_for_sentence(cand.sentence)

            scaffold_ids = [
                w.lemma_id for w in cand.words_meta
                if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name
            ]
            if scaffold_ids and session_scaffold_counts:
                max_session_count = max(session_scaffold_counts.get(sid, 0) for sid in scaffold_ids)
                session_diversity = SESSION_SCAFFOLD_DECAY ** max_session_count
            else:
                session_diversity = 1.0
            session_diversity = _relax_due_dense_penalty(session_diversity, len(overlap))

            rescue_penalty = 0.3 if cand.sentence_id in rescue_sentence_ids else 1.0
            nr_boost = NEVER_REVIEWED_BOOST if (overlap & boosted_acquiring_ids) else 1.0
            lapsed_boost = LAPSED_BOOST if (overlap & lapsed_lemma_ids) else 1.0
            preread_boost = PREREAD_BOOST if (overlap & preread_ids) else 1.0
            overdue_boost = _overdue_escalation(overlap, overdue_days_map)
            frequency_boost = frequency_priority_multiplier(overlap, due_frequency_ranks)
            history_risk_boost = _history_risk_multiplier(
                overlap,
                history_risk_scores,
            )
            cand.score = (
                (len(overlap) ** 1.5)
                * dmq
                * gfit
                * diversity
                * freshness
                * source_bonus
                * quality_multiplier
                * session_diversity
                * rescue_penalty
                * nr_boost
                * lapsed_boost
                * preread_boost
                * overdue_boost
                * frequency_boost
                * history_risk_boost
            )
            cand.score_components = {
                "due_coverage": len(overlap),
                "difficulty_match": round(dmq, 2),
                "grammar_fit": round(gfit, 2),
                "diversity": round(diversity, 2),
                "freshness": round(freshness, 2),
                "source_bonus": source_bonus,
                "quality_multiplier": round(quality_multiplier, 2),
                "session_diversity": round(session_diversity, 2),
                "rescue": rescue_penalty < 1.0,
                "never_reviewed_boost": nr_boost,
                "lapsed_boost": lapsed_boost,
                "overdue_boost": round(overdue_boost, 2),
                "frequency_boost": round(frequency_boost, 2),
                "history_risk_boost": round(history_risk_boost, 2),
                "max_history_lapse_risk": round(
                    max((history_risk_scores.get(x, 0.0) for x in overlap), default=0.0),
                    4,
                ),
            }
        options.sort(key=lambda c: c.score, reverse=True)
        for cand in options:
            if _is_near_duplicate_candidate(cand, selected):
                continue
            priority_is_acquiring = (
                knowledge_by_id.get(lid) is not None
                and knowledge_by_id[lid].knowledge_state == "acquiring"
            )
            if selector_policy == SELECTOR_POLICY_S1B and not priority_is_acquiring:
                candidate_acquiring_ids = {
                    due_id
                    for due_id in cand.due_words_covered & remaining_due
                    if (
                        knowledge_by_id.get(due_id) is not None
                        and knowledge_by_id[due_id].knowledge_state == "acquiring"
                    )
                }
                if candidate_acquiring_ids:
                    continue
            if (
                selector_policy == SELECTOR_POLICY_S1B
            ):
                candidate_coverage = len(cand.due_words_covered & remaining_due)
                best_available_coverage = max(
                    (
                        len(other.due_words_covered & remaining_due)
                        for other in candidates
                        if (
                            priority_is_acquiring
                            or not any(
                                knowledge_by_id.get(due_id) is not None
                                and knowledge_by_id[due_id].knowledge_state == "acquiring"
                                for due_id in other.due_words_covered & remaining_due
                            )
                        )
                    ),
                    default=0,
                )
                coverage_loss = best_available_coverage - candidate_coverage
                if coverage_loss > S1B_MAX_MARGINAL_COVERAGE_LOSS:
                    continue
                cand.score_components = dict(cand.score_components)
                cand.score_components.update({
                    "s1b_optional_card": opening_cards_selected >= opening_quota,
                    "s1b_candidate_coverage": candidate_coverage,
                    "s1b_best_available_coverage": best_available_coverage,
                    "s1b_marginal_coverage_loss": coverage_loss,
                    "s1b_priority_is_acquiring": priority_is_acquiring,
                })
            cand.selection_reason = (
                "frequency_due_first_s1"
                if selector_policy == SELECTOR_POLICY_S1
                else (
                    "frequency_due_first_s1b"
                    if selector_policy == SELECTOR_POLICY_S1B
                    else "frequency_due_first"
                )
            )
            cand.selection_order = len(selected) + 1
            selected.append(cand)
            opening_cards_selected += 1
            remaining_due -= cand.due_words_covered
            candidates.remove(cand)
            for w in cand.words_meta:
                if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name:
                    session_scaffold_counts[w.lemma_id] = session_scaffold_counts.get(w.lemma_id, 0) + 1
            break

    while remaining_due and len(selected) < limit and candidates:
        for c in candidates:
            overlap = c.due_words_covered & remaining_due
            if not overlap:
                c.score = 0.0
                continue
            weakest = min(stability_map.get(lid, 0.0) for lid in overlap)
            scaffold_stabs = [w.stability for w in c.words_meta
                              if w.lemma_id and not w.is_due and w.stability is not None]
            dmq = _difficulty_match_quality(weakest, scaffold_stabs)
            gfit = _grammar_fit(sentence_grammar_cache.get(c.sentence_id, []), grammar_exposure_map)
            diversity = 1.0 / (1.0 + (c.sentence.times_shown or 0))
            freshness = _scaffold_freshness(c.words_meta, knowledge_map)
            freshness = _relax_due_dense_penalty(freshness, len(overlap))
            source_bonus = _source_bonus_for_sentence(c.sentence)
            quality_multiplier = _quality_multiplier_for_sentence(c.sentence)

            # Within-session scaffold diversity: penalize reuse of scaffold words
            scaffold_ids = [w.lemma_id for w in c.words_meta
                            if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name]
            if scaffold_ids and session_scaffold_counts:
                max_session_count = max(session_scaffold_counts.get(lid, 0) for lid in scaffold_ids)
                session_diversity = SESSION_SCAFFOLD_DECAY ** max_session_count
            else:
                session_diversity = 1.0
            session_diversity = _relax_due_dense_penalty(session_diversity, len(overlap))

            rescue_penalty = 0.3 if c.sentence_id in rescue_sentence_ids else 1.0
            nr_boost = NEVER_REVIEWED_BOOST if (overlap & boosted_acquiring_ids) else 1.0
            lapsed_boost = LAPSED_BOOST if (overlap & lapsed_lemma_ids) else 1.0
            preread_boost = PREREAD_BOOST if (overlap & preread_ids) else 1.0
            overdue_boost = _overdue_escalation(overlap, overdue_days_map)
            frequency_boost = frequency_priority_multiplier(overlap, due_frequency_ranks)
            history_risk_boost = _history_risk_multiplier(
                overlap,
                history_risk_scores,
            )
            c.score = (
                (len(overlap) ** 1.5)
                * dmq
                * gfit
                * diversity
                * freshness
                * source_bonus
                * quality_multiplier
                * session_diversity
                * rescue_penalty
                * nr_boost
                * lapsed_boost
                * preread_boost
                * overdue_boost
                * frequency_boost
                * history_risk_boost
            )
            c.score_components = {
                "due_coverage": len(overlap),
                "difficulty_match": round(dmq, 2),
                "grammar_fit": round(gfit, 2),
                "diversity": round(diversity, 2),
                "freshness": round(freshness, 2),
                "source_bonus": source_bonus,
                "quality_multiplier": round(quality_multiplier, 2),
                "session_diversity": round(session_diversity, 2),
                "rescue": rescue_penalty < 1.0,
                "never_reviewed_boost": nr_boost,
                "lapsed_boost": lapsed_boost,
                "overdue_boost": round(overdue_boost, 2),
                "frequency_boost": round(frequency_boost, 2),
                "history_risk_boost": round(history_risk_boost, 2),
                "max_history_lapse_risk": round(
                    max((history_risk_scores.get(x, 0.0) for x in overlap), default=0.0),
                    4,
                ),
            }

        candidates.sort(key=lambda c: c.score, reverse=True)
        best = candidates[0]
        if best.score <= 0:
            break

        # Whole-sentence near-duplicate veto: skip when this candidate's lemma
        # set is >= JACCARD_VETO_THRESHOLD overlapping any already-selected
        # sentence. Catches the "صَامَ المُسْلِمُونَ رَمَضَانَ كُلَّهُ" /
        # "يَصُومُ المُسْلِمُونَ شَهْرَ رَمَضَانَ" pattern that scaffold-decay misses.
        if _is_near_duplicate_candidate(best, selected):
            candidates.remove(best)
            continue

        selected.append(best)
        best.selection_reason = "greedy_cover"
        best.selection_order = len(selected)
        remaining_due -= best.due_words_covered
        candidates.remove(best)

        # Track scaffold words used in this session for diversity
        for w in best.words_meta:
            if w.lemma_id and not w.is_due and not w.is_function_word and not w.is_proper_name:
                session_scaffold_counts[w.lemma_id] = session_scaffold_counts.get(w.lemma_id, 0) + 1

    # Track pre-repetition count so on-demand generation uses the right budget
    base_item_count = len(selected)

    # 3b. Within-session repetition for acquisition words.
    # Per-box target: two planned exposures. Failed words are handled by the
    # separate rating-1 retry queue, so this target does not cap relearning.
    acquiring_word_counts: dict[int, int] = {}
    acquiring_word_targets: dict[int, int] = {}
    for c in selected:
        for w in c.words_meta:
            if w.lemma_id and w.lemma_id in due_lemma_ids:
                k = knowledge_by_id.get(w.lemma_id)
                if k and k.knowledge_state == "acquiring":
                    acquiring_word_counts[w.lemma_id] = acquiring_word_counts.get(w.lemma_id, 0) + 1
                    if w.lemma_id not in acquiring_word_targets:
                        box = k.acquisition_box or 1
                        acquiring_word_targets[w.lemma_id] = (
                            BOX2_MIN_EXPOSURES if box >= 2 else BOX1_MIN_EXPOSURES
                        )

    # Allow session to grow beyond limit to fit acquisition repetitions
    acq_extra_slots = sum(
        max(0, acquiring_word_targets.get(lid, BOX1_MIN_EXPOSURES) - count)
        for lid, count in acquiring_word_counts.items()
    )
    effective_limit = limit + min(acq_extra_slots, MAX_ACQUISITION_EXTRA_SLOTS)

    selected_ids = {c.sentence_id for c in selected}
    max_target = max(acquiring_word_targets.values(), default=BOX1_MIN_EXPOSURES)
    for target_count in range(2, max_target + 1):
        for acq_lid, count in list(acquiring_word_counts.items()):
            if len(selected) >= effective_limit:
                break
            if count >= acquiring_word_targets.get(acq_lid, BOX1_MIN_EXPOSURES):
                continue
            if count >= target_count:
                continue
            extra = None
            for c in candidates:
                if c.sentence_id in selected_ids:
                    continue
                if acq_lid not in {w.lemma_id for w in c.words_meta}:
                    continue
                if _is_near_duplicate_candidate(c, selected):
                    continue
                extra = c
                break
            if extra:
                extra.selection_reason = "acquisition_repeat"
                selected.append(extra)
                selected_ids.add(extra.sentence_id)
                candidates.remove(extra)
                acquiring_word_counts[acq_lid] = count + 1

    # Conservative post-selection optimization. Running after mandatory
    # acquisition repetitions lets the dominance checks protect the complete
    # returned workload and all-word breadth, not merely the base set.
    if recovery_policy_enabled and established_lapse_evidence:
        recovery_candidate_ids = {
            variant_to_canonical.get(word.lemma_id, word.lemma_id)
            for candidate in [*selected, *candidates]
            for word in candidate.words_meta
            if word.lemma_id is not None
        }
        recovery_cold_ids = _session_words_needing_intro_state(
            db,
            recovery_candidate_ids,
            knowledge_by_id,
        )
        recovery_targets = sorted(
            established_lapse_evidence,
            key=lambda lemma_id: (
                -established_lapse_evidence[lemma_id]["pre_lapse_stability"],
                -overdue_days_map.get(lemma_id, 0.0),
                lemma_id,
            ),
        )
        _apply_dominating_debt_swap(
            selected,
            candidates,
            recovery_targets,
            due_lemma_ids,
            knowledge_by_id,
            reason="established_lapse_recovery_v1",
            evidence_by_lemma_id=established_lapse_evidence,
            cold_lemma_ids=recovery_cold_ids,
            canonical_by_id=variant_to_canonical,
        )

    covered_ids = _selection_due_ids(selected)
    remaining_due = due_lemma_ids - covered_ids
    logger.info(
        f"Session build: {len(selected)}/{limit} sentences selected, "
        f"{len(remaining_due)}/{len(due_lemma_ids)} words uncovered"
    )

    # 4. Order: easy bookends, hard in middle
    ordered = _order_session(selected, stability_map)

    selected_sentence_ids = {c.sentence_id for c in ordered}

    # Log only the final post-swap selection. Logging inside the greedy loop
    # produced phantom victim events and omitted the recovery sentence.
    if log_events:
        logged_remaining_due = set(due_lemma_ids)
        logged_scaffold_counts: dict[int, int] = {}
        for order, candidate in enumerate(ordered, start=1):
            logged_remaining_due -= candidate.due_words_covered
            div_metrics = compute_sentence_diversity_score(
                candidate.words_meta,
                knowledge_map,
                logged_scaffold_counts,
            )
            log_interaction(
                event="sentence_selected",
                session_id=session_id,
                sentence_id=candidate.sentence_id,
                selection_order=order,
                selection_reason=candidate.selection_reason,
                score=round(candidate.score, 3),
                due_words_covered=len(candidate.due_words_covered),
                remaining_due=len(logged_remaining_due),
                **div_metrics,
            )
            for word in candidate.words_meta:
                if (
                    word.lemma_id
                    and not word.is_due
                    and not word.is_function_word
                    and not word.is_proper_name
                ):
                    logged_scaffold_counts[word.lemma_id] = (
                        logged_scaffold_counts.get(word.lemma_id, 0) + 1
                    )
            if (
                candidate.selection_reason
                == "established_lapse_recovery_v1"
                and candidate.primary_override_lemma_id is not None
            ):
                recovery_evidence = candidate.recovery_evidence or {}
                log_interaction(
                    event="established_lapse_recovery_selected",
                    session_id=session_id,
                    lemma_id=candidate.primary_override_lemma_id,
                    sentence_id=candidate.sentence_id,
                    pre_lapse_stability=recovery_evidence.get(
                        "pre_lapse_stability"
                    ),
                    lapse_age_days=recovery_evidence.get("lapse_age_days"),
                )
            if candidate.selection_reason == "confusion_context_rescue_v1":
                log_interaction(
                    event="confusion_context_rescue_selected",
                    session_id=session_id,
                    sentence_id=candidate.sentence_id,
                    capture_id=candidate.score_components.get(
                        "confusion_capture_id"
                    ),
                    lemma_id=candidate.primary_override_lemma_id,
                    confusor_lemma_id=candidate.score_components.get(
                        "confusor_lemma_id"
                    ),
                    confusion_age_days=candidate.score_components.get(
                        "confusion_age_days"
                    ),
                    due_words_covered=len(candidate.due_words_covered),
                )

    # Note: mapping verification happens in warm_sentence_cache (background),
    # not here. Sentences already pass generation-time verification.
    # Running LLM verification in the request path caused 15-30s timeouts.

    # Load grammar features for selected sentences
    grammar_by_sentence: dict[int, list[str]] = {}
    if selected_sentence_ids:
        sgf_rows = (
            db.query(SentenceGrammarFeature, GrammarFeature.feature_key)
            .join(GrammarFeature)
            .filter(SentenceGrammarFeature.sentence_id.in_(selected_sentence_ids))
            .all()
        )
        for sgf, feature_key in sgf_rows:
            grammar_by_sentence.setdefault(sgf.sentence_id, []).append(feature_key)

        # Also derive from lemma tags for sentences without existing grammar features
        for sid in selected_sentence_ids:
            if sid in grammar_by_sentence:
                continue
            cand = next((c for c in ordered if c.sentence_id == sid), None)
            if cand:
                feature_keys: set[str] = set()
                for w in cand.words_meta:
                    if w.lemma_id:
                        lemma = lemma_map.get(w.lemma_id)
                        if lemma and lemma.grammar_features_json:
                            feats = parse_json_column(lemma.grammar_features_json, default=[])
                            if isinstance(feats, list):
                                feature_keys.update(feats)
                if feature_keys:
                    grammar_by_sentence[sid] = list(feature_keys)

    # Build response items (shown_at is set on review submission, not here)
    card_groups = (
        _group_maintenance_passages(ordered, knowledge_by_id)
        if mode == "reading"
        else [[cand] for cand in ordered]
    )

    def _primary_lid_for_candidate(cand: SentenceCandidate) -> int:
        if (
            cand.primary_override_lemma_id is not None
            and cand.primary_override_lemma_id in cand.due_words_covered
        ):
            return cand.primary_override_lemma_id
        sent = sentence_map[cand.sentence_id]
        primary_lid = sent.target_lemma_id
        if primary_lid not in due_lemma_ids and cand.due_words_covered:
            primary_lid = next(iter(cand.due_words_covered))
        return primary_lid or next(iter(cand.due_words_covered))

    def _word_reason_for_lid(primary_lid: int) -> str:
        k = knowledge_by_id.get(primary_lid)
        if k and k.knowledge_state == "acquiring":
            return f"Acquiring (box {k.acquisition_box})"
        if k:
            stab = stability_map.get(primary_lid)
            if stab is not None:
                if stab < 1:
                    stab_label = f"{max(1, round(stab * 24))}h"
                elif stab < 30:
                    stab_label = f"{round(stab)}d"
                else:
                    stab_label = f"{stab / 30:.1f}mo"
                return f"{k.knowledge_state.title()} (stability {stab_label})"
            return k.knowledge_state.title()
        return "New"

    def _word_dicts_for_candidate(cand: SentenceCandidate) -> list[dict]:
        word_dicts = []
        for w in cand.words_meta:
            lemma = lemma_map.get(w.lemma_id) if w.lemma_id else None
            root_obj = lemma.root if lemma else None

            # Compute per-word tashkeel visibility.
            # Scaffold words (not being tested) fade at 30d; target/due words fade
            # at the user's configured threshold (default 90d) — they still need the crutch.
            if tashkeel_mode == "never":
                word_show_tashkeel = False
            elif tashkeel_mode == "fade":
                word_show_tashkeel = True
                fade_threshold = tashkeel_threshold if w.is_due else min(tashkeel_threshold / 3, 30.0)
                if w.stability is not None and w.stability >= fade_threshold:
                    word_show_tashkeel = False
            else:  # "always"
                word_show_tashkeel = True

            word_dicts.append({
                "sentence_word_id": w.sentence_word_id,
                "sentence_id": w.sentence_id,
                "position": w.position,
                "lemma_id": w.lemma_id,
                "canonical_lemma_id": _canonical_id_for_word(w.lemma_id, lemma_map),
                "surface_form": w.surface_form,
                "gloss_en": w.gloss_en,
                "stability": w.stability,
                "is_due": w.is_due,
                "is_function_word": w.is_function_word,
                "is_proper_name": w.is_proper_name,
                "knowledge_state": w.knowledge_state,
                "root": root_obj.root if root_obj else None,
                "root_meaning": root_obj.core_meaning_en if root_obj else None,
                "root_id": root_obj.root_id if root_obj else None,
                "frequency_rank": lemma.frequency_rank if lemma else None,
                "cefr_level": lemma.cefr_level if lemma else None,
                "grammar_tags": _compact_grammar_tags(lemma.grammar_features_json) if lemma else [],
                "show_tashkeel": word_show_tashkeel,
                "transliteration": transliterate_arabic(w.surface_form) if w.surface_form else None,
            })
        return word_dicts

    def _item_for_single_sentence(cand: SentenceCandidate) -> dict:
        sent = sentence_map[cand.sentence_id]
        primary_lid = _primary_lid_for_candidate(cand)

        primary_lemma = lemma_map.get(primary_lid)
        word_dicts = _word_dicts_for_candidate(cand)

        return {
            "sentence_id": cand.sentence_id,
            "sentence_ids": [cand.sentence_id],
            "card_type": "sentence",
            "arabic_text": sent.arabic_text,
            "english_translation": sent.english_translation or "",
            "transliteration": sent.transliteration,
            "audio_url": sent.audio_url,
            "primary_lemma_id": primary_lid,
            "primary_lemma_ar": primary_lemma.lemma_ar if primary_lemma else "",
            "primary_gloss_en": primary_lemma.gloss_en if primary_lemma else "",
            "words": word_dicts,
            "passage_sentences": [],
            "grammar_features": grammar_by_sentence.get(cand.sentence_id, []),
            "selection_info": {
                "reason": cand.selection_reason,
                "order": cand.selection_order,
                "score": round(cand.score, 2),
                "word_reason": _word_reason_for_lid(primary_lid),
                "components": cand.score_components,
                "due_lemma_ids": sorted(cand.due_words_covered),
                "actionable_due_lemma_ids": sorted(
                    cand.actionable_due_words_present
                ),
            },
        }

    def _item_for_passage(group: list[SentenceCandidate]) -> dict:
        sentence_ids: list[int] = []
        words: list[dict] = []
        passage_sentences: list[dict] = []
        arabic_parts: list[str] = []
        english_parts: list[str] = []
        transliteration_parts: list[str] = []
        grammar_features: set[str] = set()
        due_ids: set[int] = set()
        actionable_due_ids: set[int] = set()

        for cand in group:
            sent = sentence_map[cand.sentence_id]
            sentence_ids.append(cand.sentence_id)
            start_index = len(words)
            cand_words = _word_dicts_for_candidate(cand)
            words.extend(cand_words)
            end_index = len(words)
            passage_sentences.append({
                "sentence_id": cand.sentence_id,
                "arabic_text": sent.arabic_text,
                "english_translation": sent.english_translation or "",
                "transliteration": sent.transliteration,
                "start_index": start_index,
                "end_index": end_index,
            })
            arabic_parts.append(sent.arabic_text)
            english_parts.append(sent.english_translation or "")
            if sent.transliteration:
                transliteration_parts.append(sent.transliteration)
            grammar_features.update(grammar_by_sentence.get(cand.sentence_id, []))
            due_ids |= cand.due_words_covered
            actionable_due_ids |= cand.actionable_due_words_present

        primary_source = next((c for c in group if c.due_words_covered), group[0])
        primary_lid = _primary_lid_for_candidate(primary_source)
        if primary_lid not in due_ids and due_ids:
            primary_lid = next(iter(due_ids))
        primary_lemma = lemma_map.get(primary_lid)
        due_per_sentence = len(due_ids) / max(1, len(group))
        story = getattr(group[0].sentence, "story", None)
        passage_metadata = parse_json_column(
            getattr(story, "metadata_json", None),
            default={},
        )
        if not isinstance(passage_metadata, dict):
            passage_metadata = {}

        return {
            "sentence_id": sentence_ids[0],
            "sentence_ids": sentence_ids,
            "card_type": "passage",
            "arabic_text": "\n".join(arabic_parts),
            "english_translation": "\n".join(english_parts),
            "transliteration": "\n".join(transliteration_parts) if transliteration_parts else None,
            "audio_url": None,
            "primary_lemma_id": primary_lid,
            "primary_lemma_ar": primary_lemma.lemma_ar if primary_lemma else "",
            "primary_gloss_en": primary_lemma.gloss_en if primary_lemma else "",
            "words": words,
            "passage_sentences": passage_sentences,
            "passage_metadata": {
                "story_id": getattr(story, "id", None),
                "experiment_version": passage_metadata.get("experiment_version"),
                "narrative_mode": passage_metadata.get("narrative_mode"),
                "morphology_focus": passage_metadata.get("morphology_focus"),
                "morphology_target_lemma_id": passage_metadata.get("morphology_target_lemma_id"),
                "target_lemma_ids": passage_metadata.get("target_lemma_ids") or [],
                "target_occurrence_counts": passage_metadata.get("target_occurrence_counts") or {},
                "target_surface_form_counts": passage_metadata.get("target_surface_form_counts") or {},
            },
            "grammar_features": sorted(grammar_features),
            "selection_info": {
                "reason": "maintenance_passage",
                "order": min((c.selection_order for c in group), default=0),
                "score": round(sum(c.score for c in group), 2),
                "word_reason": (
                    f"Maintenance passage: {len(due_ids)} due words "
                    f"in {len(group)} sentences"
                ),
                "components": {
                    "passage": True,
                    "sentence_count": len(group),
                    "due_coverage": len(due_ids),
                    "actionable_due_words_present": len(actionable_due_ids),
                    "due_per_sentence": round(due_per_sentence, 2),
                },
                "due_lemma_ids": sorted(due_ids),
                "actionable_due_lemma_ids": sorted(actionable_due_ids),
            },
        }

    items: list[dict] = []
    for group in card_groups:
        if len(group) == 1:
            items.append(_item_for_single_sentence(group[0]))
        else:
            items.append(_item_for_passage(group))

    db.commit()

    result = _with_fallbacks(
        db, session_id, due_lemma_ids, stability_map, total_due, items, limit,
        covered_ids,
        reintro_cards=reintro_cards,
        knowledge_by_id=knowledge_by_id,
        all_knowledge=all_knowledge,
        base_item_count=base_item_count,
        mode=mode,
        allow_intro_mutations=allow_intro_mutations,
        selector_policy=selector_policy,
    )
    result["followup_fragments"] = followup_fragments
    if isinstance(result.get("selection_diagnostics"), dict):
        result["selection_diagnostics"]["followup_fragment_cards"] = len(followup_fragments)
    return result


MAX_REINTRO_PER_SESSION = 3
STRUGGLING_MIN_SEEN = 3
REINTRO_TEST_WINDOW_CARDS = 5


_GENERIC_ULK_SOURCES = {None, "study", "encountered", "auto_intro", "collateral", "leech_reintro"}


def _intro_source_priority(source: str | None) -> int:
    """Priority for choosing which cold words get scarce intro-card slots."""
    return {
        "textbook_scan": 100,
        "book": 90,
        "story_import": 80,
        "duolingo": 70,
        "frequency_core": 60,
        "collateral": 20,
    }.get(source, 0)


def _display_source(ulk, lemma) -> str | None:
    """Return only specific learning provenance, not dictionary provenance.

    Generic/collateral learning paths used to fall back to ``lemma.source`` and
    could show labels such as Duolingo even when Duolingo was merely lexical
    provenance. That made the curriculum source look wrong.
    """
    ulk_source = ulk.source if ulk else None
    return ulk_source if ulk_source not in _GENERIC_ULK_SOURCES else None


def _build_reintro_cards(
    db: Session,
    struggling_ids: set[int],
    limit: int = MAX_REINTRO_PER_SESSION,
    intro_kind: str | None = None,
    trigger_background_enrichment: bool = True,
) -> list[dict]:
    """Build rich introduction-style cards for struggling words."""
    if not struggling_ids:
        return []

    from app.services.word_selector import get_root_family

    lemmas = (
        db.query(Lemma)
        .options(joinedload(Lemma.root))
        .filter(Lemma.lemma_id.in_(struggling_ids), Lemma.gates_completed_at.isnot(None))
        .all()
    )

    # Sort by times_seen descending (most seen but still failing = highest
    # priority). For first-time cards where times_seen ties at zero, preserve
    # curriculum priority so textbook-scan words beat incidental collateral.
    ulk_map: dict[int, UserLemmaKnowledge] = {}
    for k in db.query(UserLemmaKnowledge).filter(
        UserLemmaKnowledge.lemma_id.in_(struggling_ids)
    ).all():
        ulk_map[k.lemma_id] = k

    lemmas.sort(
        key=lambda l: (
            (ulk_map.get(l.lemma_id) and ulk_map[l.lemma_id].times_seen) or 0,
            _intro_source_priority(
                ulk_map[l.lemma_id].source if l.lemma_id in ulk_map else None
            ),
        ),
        reverse=True,
    )

    # Ensure enrichment exists for intro card words (forms, etymology, memory hooks).
    # Trigger background enrichment for any words missing data so cards are info-dense.
    needs_enrichment = [
        l for l in lemmas[:limit]
        if not l.forms_json or not l.etymology_json or not l.memory_hooks_json
    ]
    if needs_enrichment and trigger_background_enrichment:
        from app.services.background_threads import start_daemon
        from app.services.lemma_enrichment import enrich_lemmas_batch
        from app.services.memory_hooks import generate_memory_hooks

        enrich_ids = [l.lemma_id for l in needs_enrichment if not l.forms_json or not l.etymology_json]
        hooks_ids = [l.lemma_id for l in needs_enrichment if not l.memory_hooks_json]

        if enrich_ids:
            start_daemon(enrich_lemmas_batch, enrich_ids)
        for lid in hooks_ids:
            start_daemon(generate_memory_hooks, lid)

        logger.info(
            f"Triggered background enrichment for intro cards: "
            f"{len(enrich_ids)} forms/etymology, {len(hooks_ids)} memory hooks"
        )


    # Batch-lookup FrequencyCoreEntry by canonical lemma_id for the rare-word
    # warning banner. NULL rank = not in the top-3000 frequency curriculum
    # (FrequencyCoreEntry deliberately excludes function words; cards reach
    # here only after _drop_function_and_proper_name_lemma_ids upstream).
    fce_lookup_ids = {
        (lemma.canonical_lemma_id or lemma.lemma_id) for lemma in lemmas[:limit]
    }
    fce_map: dict[int, tuple[int, int]] = {}
    if fce_lookup_ids:
        for row in (
            db.query(FrequencyCoreEntry.lemma_id, FrequencyCoreEntry.core_rank, FrequencyCoreEntry.broad_source_count)
            .filter(FrequencyCoreEntry.lemma_id.in_(fce_lookup_ids))
            .all()
        ):
            fce_map[row.lemma_id] = (row.core_rank, row.broad_source_count)

    cards = []
    for lemma in lemmas[:limit]:
        k = ulk_map.get(lemma.lemma_id)
        root_obj = lemma.root

        # Get root family with knowledge states
        family = []
        if root_obj:
            family = get_root_family(db, root_obj.root_id)

        canon_id = lemma.canonical_lemma_id or lemma.lemma_id
        fce_rank, fce_source_count = fce_map.get(canon_id, (None, None))

        card = {
            "lemma_id": lemma.lemma_id,
            "lemma_ar": lemma.lemma_ar,
            "gloss_en": lemma.gloss_en,
            "pos": lemma.pos,
            "transliteration": lemma.transliteration_ala_lc,
            "root": root_obj.root if root_obj else None,
            "root_meaning": root_obj.core_meaning_en if root_obj else None,
            "root_id": root_obj.root_id if root_obj else None,
            "forms_json": lemma.forms_json,
            "forms_translit": transliterate_forms(lemma.forms_json) if lemma.forms_json else None,
            "example_ar": lemma.example_ar,
            "example_en": lemma.example_en,
            "audio_url": lemma.audio_url,
            "grammar_features": lemma.grammar_features_json or [],
            "grammar_details": [],
            "times_seen": k.times_seen if k else 0,
            "root_family": family,
            "memory_hooks": lemma.memory_hooks_json,
            "etymology": lemma.etymology_json,
            "word_card": lemma.word_card_json,
            "wazn": lemma.wazn,
            "wazn_meaning": lemma.wazn_meaning,
            "source": _display_source(k, lemma),
            "frequency_rank": fce_rank,
            "frequency_source_count": fce_source_count,
        }
        if intro_kind:
            card["intro_kind"] = intro_kind
        cards.append(card)

    return cards


RESCUE_MIN_SEEN = 4
RESCUE_MAX_ACCURACY = 0.50
RESCUE_COOLDOWN_DAYS = 7
# Struggling-word reintro cards re-fire every session build until the word's
# first correct review; with several sessions per day the same card repeated
# up to 9× in 3 days (حَشَرَة #4230, observed 2026-07-20). The frontend ack
# (/reintro-result) now stamps experiment_intro_shown_at, and this cooldown
# suppresses another reintro card for the same lemma until it elapses.
# 20h (not 24) so a once-daily rhythm with uneven session times still allows
# one card per day.
REINTRO_SHOWN_COOLDOWN_HOURS = 20
# When both new-word and rescue candidates are present, guarantee rescue this
# many of the INTRO_NEW_CARDS_PER_SESSION slots. Without a reservation, a
# large explicit import (202 words on 2026-07-15) fills all 6 slots with new
# cards for weeks and rescue re-teaching is fully starved.
RESCUE_RESERVED_SLOTS = 2


INTRO_CARDS_BASE = 4
INTRO_CARDS_MAX = 6
# Ceiling on first-time intro cards in a single session. Without this, every
# encountered word promoted to acquiring (via OCR + collateral + cold-promoter)
# stacks an intro card up front; sessions filled with 10–15 cards before any
# practice. The 30/day cap inside start_acquisition still controls absolute
# volume — this just spaces it across roughly 5 sessions.
INTRO_NEW_CARDS_PER_SESSION = 6


def _dynamic_intro_cap(db: Session) -> int:
    """Scale intro card cap based on un-introed acquiring word backlog.

    Base 4, +1 per 15 un-introed words, capped at 6. Tightened 2026-04-27 from
    base=5/max=10 — production data showed sessions of 25 sentences with 10
    intros (40% intro density), with 9/17 sessions placing the last intro in
    the final 25% of the session. Lowering the cap shifts excess intros to
    later sessions and keeps any single session readable.
    """
    unintro_count = (
        db.query(UserLemmaKnowledge)
        .filter(
            maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring",
            (UserLemmaKnowledge.times_seen == 0) | (UserLemmaKnowledge.times_seen.is_(None)),
            UserLemmaKnowledge.experiment_intro_shown_at.is_(None),
        )
        .count()
    )
    return min(INTRO_CARDS_MAX, INTRO_CARDS_BASE + unintro_count // 15)


def _build_intro_cards(
    db: Session,
    knowledge_by_id: dict[int, UserLemmaKnowledge],
    eligible_ids: set[int],
    trigger_background_enrichment: bool = True,
) -> list[dict]:
    """Build intro cards for new and struggling words.

    Two categories:
    1. New words (times_seen == 0) — first-encounter teaching card
    2. Rescue words (acquiring, ≥4 reviews, <50% accuracy) — re-teaching
       for stuck words, with a 7-day cooldown between rescue cards.

    Cards are limited to non-function words that appear in this session.
    Textbook imports are ordinary new words now: they stay encountered until
    promoted by start_acquisition(), where they count against the same daily
    and recovery budgets as all other new vocabulary.
    """
    now = datetime.now(timezone.utc)
    cooldown_cutoff = now - timedelta(days=RESCUE_COOLDOWN_DAYS)

    new_card_ids = set()
    rescue_card_ids = set()
    for lid, ulk in knowledge_by_id.items():
        if ulk.knowledge_state != "acquiring":
            continue

        # Skip variants whose canonical is already known/learning
        lemma = db.get(Lemma, lid)
        if lemma and lemma.canonical_lemma_id and lemma.canonical_lemma_id != lid:
            canon_ulk = knowledge_by_id.get(lemma.canonical_lemma_id)
            if canon_ulk and canon_ulk.knowledge_state in ("known", "learning"):
                continue

        # Category 1: New words (never reviewed)
        if (
            (ulk.times_seen or 0) == 0
            and ulk.experiment_intro_shown_at is None
            # Skip intro cards for words already familiar from real encounters.
            # OCR occurrence counts are import evidence, not learner familiarity.
            and ((ulk.total_encounters or 0) < 5 or ulk.source == "textbook_scan")
        ):
            # Skip if user already demonstrated recognition (e.g. Quran promotion
            # means they recognized the word in 3+ understood verses)
            if (ulk.times_correct or 0) > 0 or ulk.source == "quran":
                continue
            new_card_ids.add(lid)
            continue

        # Category 2: Rescue cards for stuck words
        times_seen = ulk.times_seen or 0
        times_correct = ulk.times_correct or 0
        if times_seen >= RESCUE_MIN_SEEN:
            accuracy = times_correct / times_seen
            if accuracy < RESCUE_MAX_ACCURACY:
                # Only show if not recently shown (cooldown)
                if ulk.experiment_intro_shown_at is None:
                    rescue_card_ids.add(lid)
                else:
                    shown_at = ulk.experiment_intro_shown_at
                    if shown_at.tzinfo is None:
                        shown_at = shown_at.replace(tzinfo=timezone.utc)
                    if shown_at < cooldown_cutoff:
                        rescue_card_ids.add(lid)

    new_card_ids &= eligible_ids
    rescue_card_ids &= eligible_ids

    # Backstop: even if a function word or proper name has knowledge_state="acquiring"
    # in the DB (e.g. legacy book imports stamped a ULK row before the upstream
    # filter existed), do not render a card for it.
    drop_ids = set(new_card_ids) | set(rescue_card_ids)
    if drop_ids:
        kept = set(_drop_function_and_proper_name_lemma_ids(db, drop_ids))
        new_card_ids &= kept
        rescue_card_ids &= kept

    if not new_card_ids and not rescue_card_ids:
        return []

    rescue_dynamic_cap = _dynamic_intro_cap(db)
    # `INTRO_NEW_CARDS_PER_SESSION` is the total ceiling on intro cards in a
    # session. Priority order: new (real learning) > rescue (re-teach), but
    # rescue keeps a small reservation so a large new-word backlog (e.g. an
    # explicit 200-word import) can't starve re-teaching for weeks.
    total_budget = INTRO_NEW_CARDS_PER_SESSION
    rescue_reserve = min(RESCUE_RESERVED_SLOTS, len(rescue_card_ids), rescue_dynamic_cap)

    new_cards = _build_reintro_cards(
        db,
        new_card_ids,
        limit=min(len(new_card_ids), total_budget - rescue_reserve),
        trigger_background_enrichment=trigger_background_enrichment,
    )
    remaining = max(0, total_budget - len(new_cards))
    rescue_cards = (
        _build_reintro_cards(
            db,
            rescue_card_ids,
            limit=min(len(rescue_card_ids), remaining, rescue_dynamic_cap),
            trigger_background_enrichment=trigger_background_enrichment,
        )
        if remaining > 0 and rescue_dynamic_cap > 0
        else []
    )
    return new_cards + rescue_cards


MAX_ON_DEMAND_PER_SESSION = 10


def _find_pregenerated_sentences_for_words(
    db: Session,
    target_lemma_ids: set[int],
    stability_map: dict[int, float],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
    all_knowledge: list,
    limit: int,
    mode: str = "reading",
) -> list[dict]:
    """Find pre-generated sentences for newly introduced words (no LLM calls).

    Used during fill phase to populate sessions from the existing sentence pool.
    All sentence generation happens in background (warm_sentence_cache / cron).
    """
    import logging
    from sqlalchemy import or_

    logger = logging.getLogger(__name__)

    if not target_lemma_ids:
        return []

    # Query sentences containing target words
    sentence_words = (
        db.query(SentenceWord)
        .filter(SentenceWord.lemma_id.in_(target_lemma_ids))
        .all()
    )
    sentence_ids_with_target = {sw.sentence_id for sw in sentence_words}
    if not sentence_ids_with_target:
        logger.info(f"Pre-gen fill: {len(target_lemma_ids)} words, 0 sentences found")
        return []

    # Recency filter (same cutoffs as build_session)
    now = datetime.now(timezone.utc)
    cutoff_unrated = now - timedelta(days=30)
    cutoff_partial = now - timedelta(hours=4)
    cutoff_no_idea = now - timedelta(minutes=30)

    if mode == "listening":
        comp_col = Sentence.last_listening_comprehension
        shown_col = Sentence.last_listening_shown_at
    else:
        comp_col = Sentence.last_reading_comprehension
        shown_col = Sentence.last_reading_shown_at

    sentences = (
        db.query(Sentence)
        .filter(
            Sentence.id.in_(sentence_ids_with_target),
            reviewable_sentence_clauses(),
            _sentence_review_queue_source_clause(),
            _never_understood_in_mode_clause(mode),
            or_(
                shown_col.is_(None),
                (comp_col == "partial") & (shown_col < cutoff_partial),
                (comp_col == "no_idea") & (shown_col < cutoff_no_idea),
                (comp_col.is_(None)) & (shown_col < cutoff_unrated),
            ),
        )
        .all()
    )

    # Rescue pass for words with no fresh sentences
    fresh_sent_ids = {s.id for s in sentences}
    words_with_fresh = {
        sw.lemma_id for sw in sentence_words
        if sw.sentence_id in fresh_sent_ids and sw.lemma_id in target_lemma_ids
    }
    rescue_sentence_ids: set[int] = set()
    words_needing_rescue = target_lemma_ids - words_with_fresh
    if words_needing_rescue:
        rescue_sw_rows = [
            sw for sw in sentence_words
            if sw.lemma_id in words_needing_rescue and sw.sentence_id not in fresh_sent_ids
        ]
        potential_rescue_ids = {sw.sentence_id for sw in rescue_sw_rows}
        if potential_rescue_ids:
            rescue_sents = (
                db.query(Sentence)
                .filter(
                    Sentence.id.in_(potential_rescue_ids),
                    reviewable_sentence_clauses(),
                    _sentence_review_queue_source_clause(),
                    _never_understood_in_mode_clause(mode),
                    comp_col.in_(("partial", "no_idea")),
                )
                .all()
            )
            if rescue_sents:
                rescue_sentence_ids = {s.id for s in rescue_sents}
                sentences.extend(rescue_sents)

    if not sentences:
        logger.info(f"Pre-gen fill: {len(target_lemma_ids)} words, 0 sentences after filters")
        return []

    sentence_map = {s.id: s for s in sentences}

    # Load all sentence words for these sentences
    all_sw = (
        db.query(SentenceWord)
        .filter(SentenceWord.sentence_id.in_(sentence_map.keys()))
        .order_by(SentenceWord.sentence_id, SentenceWord.position)
        .all()
    )
    sw_by_sentence: dict[int, list[SentenceWord]] = {}
    for sw in all_sw:
        sw_by_sentence.setdefault(sw.sentence_id, []).append(sw)

    # Load lemma info
    all_lemma_ids = {sw.lemma_id for sw in all_sw if sw.lemma_id}
    all_lemma_ids |= target_lemma_ids
    lemmas = (
        db.query(Lemma).options(joinedload(Lemma.root))
        .filter(Lemma.lemma_id.in_(all_lemma_ids))
        .all()
    ) if all_lemma_ids else []
    lemma_map = {l.lemma_id: l for l in lemmas}
    # Expand the map to cover the full canonical chain so that
    # `_canonical_id_for_word` reaches the ROOT canonical, not the first hop.
    # Without this, a sentence whose word is a multi-hop variant Y→Z→C reports
    # `canonical_lemma_id=Z` to the client, the intro card for the root C never
    # matches any sentence's words, and the frontend orphan-flushes it to the
    # end of the session — producing the "intro card with no sentence containing
    # that word" + "intro as last card" complaints (2026-05-06).
    needed = {l.canonical_lemma_id for l in lemma_map.values() if l.canonical_lemma_id}
    while needed - set(lemma_map.keys()):
        rows = db.query(Lemma).filter(Lemma.lemma_id.in_(needed - set(lemma_map.keys()))).all()
        if not rows:
            break
        for lo in rows:
            lemma_map[lo.lemma_id] = lo
            if lo.canonical_lemma_id:
                needed.add(lo.canonical_lemma_id)
    knowledge_map = {k.lemma_id: k for k in all_knowledge} if all_knowledge else {}

    # The target set contains the intended fill obligations.  Add every other
    # obligation that is actually due now, because collateral words still earn
    # scheduling credit at the review endpoint and therefore add real work.
    all_actionable_due_ids = set(target_lemma_ids)
    for knowledge in all_knowledge or []:
        if knowledge.knowledge_state == "acquiring":
            due_at = knowledge.acquisition_next_due
            if due_at is not None:
                if due_at.tzinfo is None:
                    due_at = due_at.replace(tzinfo=timezone.utc)
                if due_at <= now:
                    all_actionable_due_ids.add(knowledge.lemma_id)
        elif (
            knowledge.knowledge_state in {"known", "learning", "lapsed"}
            and knowledge.fsrs_card_json
        ):
            due_at = _get_due_dt(knowledge)
            if due_at is not None and due_at <= now:
                all_actionable_due_ids.add(knowledge.lemma_id)

    # Build candidates with comprehensibility gate
    today_start_fb = now.replace(hour=0, minute=0, second=0, microsecond=0)
    candidates: list[SentenceCandidate] = []
    for sent in sentences:
        sws = sw_by_sentence.get(sent.id, [])
        due_covered: set[int] = set()
        actionable_due_present: set[int] = set()
        word_metas: list[WordMeta] = []
        scaffold_stabilities: list[float] = []

        for sw in sws:
            lemma = lemma_map.get(sw.lemma_id) if sw.lemma_id else None
            is_name = bool(lemma and lemma.word_category == "proper_name")
            stab = stability_map.get(sw.lemma_id, 0.0) if sw.lemma_id else None
            is_due = (
                sw.lemma_id in target_lemma_ids
                if sw.lemma_id and not is_name
                else False
            )

            k_state = "new"
            is_fresh_today = False
            if sw.lemma_id:
                k = knowledge_map.get(sw.lemma_id) or knowledge_by_id.get(sw.lemma_id)
                if k:
                    k_state = k.knowledge_state or "new"
                    if k_state == "acquiring" and (k.times_correct or 0) == 0:
                        started = k.acquisition_started_at
                        if started:
                            if started.tzinfo is None:
                                started = started.replace(tzinfo=timezone.utc)
                            if started >= today_start_fb:
                                is_fresh_today = True

            bare = strip_diacritics(sw.surface_form)
            is_func = (
                is_function_word_lemma(
                    lemma.lemma_ar_bare, lemma.function_word_override
                )
                if lemma
                else _is_function_word(bare)
            )
            gloss = lemma.gloss_en if lemma else FUNCTION_WORD_GLOSSES.get(bare)
            if not gloss:
                bare_norm = normalize_alef(strip_tatweel(bare))
                gloss = FUNCTION_WORD_GLOSSES.get(bare_norm)
            wm = WordMeta(
                sentence_word_id=sw.id,
                sentence_id=sw.sentence_id,
                position=sw.position,
                lemma_id=sw.lemma_id,
                surface_form=sw.surface_form,
                gloss_en=gloss,
                stability=stab,
                is_due=is_due,
                is_function_word=is_func,
                is_proper_name=is_name,
                knowledge_state=k_state,
                is_fresh_today=is_fresh_today,
            )
            word_metas.append(wm)

            if sw.lemma_id and is_due and not is_name:
                due_covered.add(sw.lemma_id)
            elif sw.lemma_id and stab is not None:
                scaffold_stabilities.append(stab)

            effective_id = _canonical_id_for_word(sw.lemma_id, lemma_map)
            if (
                effective_id
                and not is_name
                and (
                    effective_id in all_actionable_due_ids
                    or sw.lemma_id in all_actionable_due_ids
                )
            ):
                actionable_due_present.add(effective_id)

        if not due_covered:
            continue
        if not _within_due_density_cap(actionable_due_present):
            continue

        # Comprehensibility gate (same logic as main gate; fresh-today acquiring counts as unknown).
        scaffold = [w for w in word_metas if not w.is_function_word and not w.is_due and not w.is_proper_name]
        total_scaffold = len(scaffold)
        known_scaffold = sum(
            1 for w in scaffold
            if w.knowledge_state in ("known", "learning", "lapsed", "acquiring") and not w.is_fresh_today
        )
        if total_scaffold > 0 and known_scaffold / total_scaffold < COMPREHENSIBILITY_THRESHOLD:
            continue
        unknown_scaffold = total_scaffold - known_scaffold
        if unknown_scaffold > MAX_UNKNOWN_SCAFFOLD:
            continue

        if _book_sentence_blocked_for_acquiring(sent, word_metas):
            continue

        weakest = min(stability_map.get(lid, 0.0) for lid in due_covered)
        dmq = _difficulty_match_quality(weakest, scaffold_stabilities)
        diversity = 1.0 / (1.0 + (sent.times_shown or 0))
        freshness = _scaffold_freshness(word_metas, knowledge_map)
        rescue_penalty = 0.3 if sent.id in rescue_sentence_ids else 1.0
        score = (len(due_covered) ** 1.5) * dmq * diversity * freshness * rescue_penalty

        candidates.append(SentenceCandidate(
            sentence_id=sent.id,
            sentence=sent,
            words_meta=word_metas,
            due_words_covered=due_covered,
            actionable_due_words_present=actionable_due_present,
            score=score,
            score_components={
                "due_coverage": len(due_covered),
                "actionable_due_words_present": len(actionable_due_present),
            },
        ))

    # Greedy set cover
    selected: list[SentenceCandidate] = []
    remaining = set(target_lemma_ids)
    while remaining and len(selected) < limit and candidates:
        candidates.sort(key=lambda c: c.score, reverse=True)
        best = candidates[0]
        if best.score <= 0:
            break
        if _is_near_duplicate_candidate(best, selected):
            candidates.remove(best)
            continue
        selected.append(best)
        remaining -= best.due_words_covered
        candidates.remove(best)

    logger.info(
        f"Pre-gen fill: {len(target_lemma_ids)} words, "
        f"{len(sentence_map)} sentences found, {len(selected)} selected"
    )

    # Build item dicts
    items: list[dict] = []
    for cand in selected:
        sent = sentence_map[cand.sentence_id]
        primary_lid = sent.target_lemma_id
        if primary_lid not in target_lemma_ids and cand.due_words_covered:
            primary_lid = next(iter(cand.due_words_covered))
        primary_lemma = lemma_map.get(primary_lid)

        word_dicts = []
        for w in cand.words_meta:
            lemma = lemma_map.get(w.lemma_id) if w.lemma_id else None
            root_obj = lemma.root if lemma else None
            word_dicts.append({
                "sentence_word_id": w.sentence_word_id,
                "sentence_id": w.sentence_id,
                "position": w.position,
                "lemma_id": w.lemma_id,
                "canonical_lemma_id": _canonical_id_for_word(w.lemma_id, lemma_map),
                "surface_form": w.surface_form,
                "gloss_en": w.gloss_en,
                "stability": w.stability,
                "is_due": w.is_due,
                "is_function_word": w.is_function_word,
                "is_proper_name": w.is_proper_name,
                "knowledge_state": w.knowledge_state,
                "root": root_obj.root if root_obj else None,
                "root_meaning": root_obj.core_meaning_en if root_obj else None,
                "root_id": root_obj.root_id if root_obj else None,
                "frequency_rank": lemma.frequency_rank if lemma else None,
                "cefr_level": lemma.cefr_level if lemma else None,
                "grammar_tags": _compact_grammar_tags(lemma.grammar_features_json) if lemma else [],
                "show_tashkeel": True,
                "transliteration": transliterate_arabic(w.surface_form) if w.surface_form else None,
            })

        items.append({
            "sentence_id": cand.sentence_id,
            "arabic_text": sent.arabic_text,
            "english_translation": sent.english_translation or "",
            "transliteration": sent.transliteration,
            "audio_url": sent.audio_url,
            "primary_lemma_id": primary_lid,
            "primary_lemma_ar": primary_lemma.lemma_ar if primary_lemma else "",
            "primary_gloss_en": primary_lemma.gloss_en if primary_lemma else "",
            "words": word_dicts,
            "grammar_features": [],
            "selection_info": {
                "reason": "fill_pregen",
                "order": len(items) + 1,
                "score": round(cand.score, 2),
                "word_reason": "Auto-introduced (pre-generated)",
                "components": cand.score_components,
                "due_lemma_ids": sorted(cand.due_words_covered),
                "actionable_due_lemma_ids": sorted(
                    cand.actionable_due_words_present
                ),
            },
        })

    return items


def _session_intro_eligible_lemma_ids(db: Session, items: list[dict]) -> set[int]:
    """Return canonical content-word lemma IDs that appear in session items.

    Excludes function words (`is_function_word` flag from WordMeta) and proper
    names (`is_proper_name` flag) — neither category receives intro cards or
    cold-promotion to acquiring.
    """
    raw_ids: set[int] = set()
    for item in items:
        for word in item.get("words", []) or []:
            if word.get("is_function_word") or word.get("is_proper_name"):
                continue
            lid = word.get("lemma_id")
            if isinstance(lid, int):
                raw_ids.add(lid)
    if not raw_ids:
        return set()

    lemma_map = {
        l.lemma_id: l
        for l in db.query(Lemma).filter(Lemma.lemma_id.in_(raw_ids)).all()
    }
    needed = {l.canonical_lemma_id for l in lemma_map.values() if l.canonical_lemma_id}
    while needed - set(lemma_map.keys()):
        rows = db.query(Lemma).filter(Lemma.lemma_id.in_(needed - set(lemma_map.keys()))).all()
        if not rows:
            break
        for l in rows:
            lemma_map[l.lemma_id] = l
            if l.canonical_lemma_id:
                needed.add(l.canonical_lemma_id)

    resolved: set[int] = set()
    for lid in raw_ids:
        current = lemma_map.get(lid)
        seen: set[int] = set()
        while current and current.canonical_lemma_id and current.canonical_lemma_id not in seen:
            seen.add(current.lemma_id)
            current = lemma_map.get(current.canonical_lemma_id)
        resolved.add(current.lemma_id if current else lid)
    return resolved


def _session_words_needing_intro_state(
    db: Session,
    lemma_ids: set[int],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> set[int]:
    """Return cold session lemma IDs eligible for acquisition promotion.

    This helper is read-only with respect to the database. It is shared by the
    normal promoter and speculative-session filter so a prefetched card can
    never expose a cold word that the live path would have taught first.

    Sentence review already auto-introduces unknown collateral words after the
    card is answered. Doing it here preserves that learning flow while allowing
    the intro card to appear before the sentence.

    Function words (`ل`, `هم`, `في`, …) and proper names (Heidi, Ali, …) are
    excluded — they never receive intro cards (CLAUDE.md invariants). Without
    this guard, an unmapped proper-name surface auto-created by step 0b would
    flow encountered → acquiring → intro card the moment a sentence containing
    it became eligible.
    """
    if not lemma_ids:
        return set()

    missing_ids = lemma_ids - set(knowledge_by_id.keys())
    if missing_ids:
        for ulk in (
            db.query(UserLemmaKnowledge)
            .filter(UserLemmaKnowledge.lemma_id.in_(missing_ids))
            .all()
        ):
            knowledge_by_id[ulk.lemma_id] = ulk

    candidate_ids: list[int] = []
    for lid in lemma_ids:
        ulk = knowledge_by_id.get(lid)
        if ulk is None:
            candidate_ids.append(lid)
            continue
        if ulk.knowledge_state != "encountered":
            continue
        if ulk.experiment_intro_shown_at is not None:
            continue
        if (ulk.total_encounters or 0) >= 5 and ulk.source != "textbook_scan":
            continue
        if (ulk.times_seen or 0) != 0 or (ulk.times_correct or 0) > 0:
            continue
        if ulk.source == "quran":
            continue
        candidate_ids.append(lid)
    if not candidate_ids:
        return set()

    candidate_ids = _drop_function_and_proper_name_lemma_ids(db, candidate_ids)
    return set(candidate_ids)


def _ensure_session_words_have_intro_state(
    db: Session,
    lemma_ids: set[int],
    knowledge_by_id: dict[int, UserLemmaKnowledge],
) -> bool:
    """Promote eligible cold session words early so they get intro cards."""
    candidate_ids = list(
        _session_words_needing_intro_state(db, lemma_ids, knowledge_by_id)
    )
    if not candidate_ids:
        return False

    # Per-session cap on the cold promoter so we don't mass-promote 10+
    # encountered words at once. The 30/day cap inside start_acquisition
    # still hard-limits absolute volume; this just shapes the curve so the
    # session doesn't front-load 10 intro cards.
    candidate_ids.sort(
        key=lambda lid: _intro_source_priority(
            knowledge_by_id[lid].source if lid in knowledge_by_id else None
        ),
        reverse=True,
    )
    candidate_ids = candidate_ids[:INTRO_NEW_CARDS_PER_SESSION]

    from app.services.acquisition_service import start_acquisition

    any_promoted = False
    for lid in candidate_ids:
        existing = knowledge_by_id.get(lid)
        intro_source = (
            existing.source
            if existing
            and existing.source
            in {"textbook_scan", "book", "story_import", "duolingo", "frequency_core"}
            else "collateral"
        )
        ulk = start_acquisition(
            db,
            lemma_id=lid,
            source=intro_source,
            due_immediately=False,
        )
        knowledge_by_id[lid] = ulk
        if ulk.knowledge_state == "acquiring":
            any_promoted = True
    return any_promoted


def _item_contains_any_lemma(item: dict, lemma_ids: set[int]) -> bool:
    """Return whether a response item contains any canonical lemma in ``lemma_ids``."""
    for word in item.get("words", []) or []:
        effective_id = word.get("canonical_lemma_id") or word.get("lemma_id")
        if effective_id in lemma_ids:
            return True
    return False


def _covered_due_ids_from_items(items: list[dict], due_lemma_ids: set[int]) -> set[int]:
    """Recompute actual due coverage after speculative-card filtering."""
    covered: set[int] = set()
    for item in items:
        selection_due = (item.get("selection_info") or {}).get("due_lemma_ids") or []
        covered.update(lid for lid in selection_due if lid in due_lemma_ids)
        for word in item.get("words", []) or []:
            if not word.get("is_due"):
                continue
            effective_id = word.get("canonical_lemma_id") or word.get("lemma_id")
            if effective_id in due_lemma_ids:
                covered.add(effective_id)
    return covered


def _drop_function_and_proper_name_lemma_ids(
    db: Session, lemma_ids: list[int] | set[int]
) -> list[int]:
    """Filter lemma IDs that should never get intro cards or auto-promotion.

    Per CLAUDE.md: function words and proper names are inert in the SRS
    pipeline — they earn no FSRS / acquisition credit and never get intro
    cards. The check is by lemma row (`word_category == "proper_name"`) and
    by lemma-aware lookup against `FUNCTION_WORD_GLOSSES`.
    """
    if not lemma_ids:
        return []
    lemmas = (
        db.query(Lemma)
        .filter(Lemma.lemma_id.in_(list(lemma_ids)))
        .all()
    )
    by_id = {l.lemma_id: l for l in lemmas}
    keep: list[int] = []
    for lid in lemma_ids:
        lem = by_id.get(lid)
        if lem is None:
            keep.append(lid)
            continue
        if lem.word_category == "proper_name":
            continue
        if is_function_word_lemma(
            lem.lemma_ar_bare, lem.function_word_override
        ):
            continue
        keep.append(lid)
    return keep


def _due_test_sentence_id(item: dict, lemma_id: int) -> int | None:
    """Return the exact sentence testing ``lemma_id`` in a review item.

    Merely appearing as a scaffold word is not enough: the word must be marked
    due in the returned item. Passage cards retain each word's sentence ID, so
    the pairing can still point at the precise sentence inside the passage.
    """
    selection_due_ids = set(
        (item.get("selection_info") or {}).get("due_lemma_ids") or []
    )
    if lemma_id not in selection_due_ids:
        return None

    for word in item.get("words") or []:
        if not word.get("is_due"):
            continue
        word_ids = {
            word.get("lemma_id"),
            word.get("canonical_lemma_id"),
        }
        if lemma_id in word_ids:
            return word.get("sentence_id") or item.get("sentence_id")
    return None


def _reserve_reintro_tests(
    items: list[dict],
    reintro_cards: list[dict] | None,
) -> tuple[list[dict], list[dict]]:
    """Keep only reintros with an exact test reserved within five cards.

    Reintro cards render as a short block before the sentence flow. Moving
    their paired review items to the front guarantees the first reintro's test
    is at most ``MAX_REINTRO_PER_SESSION - 1`` reintros plus three sentence
    cards away. The explicit distance check keeps the invariant safe if either
    limit changes later.
    """
    pairings: list[tuple[dict, int, int]] = []
    for card in reintro_cards or []:
        lemma_id = card.get("lemma_id")
        if not isinstance(lemma_id, int):
            continue
        for item_index, item in enumerate(items):
            sentence_id = _due_test_sentence_id(item, lemma_id)
            if sentence_id is not None:
                pairings.append((card, item_index, sentence_id))
                break

    while pairings:
        paired_item_indexes = list(dict.fromkeys(pair[1] for pair in pairings))
        paired_positions = {
            item_index: position
            for position, item_index in enumerate(paired_item_indexes)
        }
        kept = []
        for card_index, pairing in enumerate(pairings):
            _, item_index, _ = pairing
            visible_distance = (
                len(pairings)
                - card_index
                - 1
                + paired_positions[item_index]
                + 1
            )
            if visible_distance <= REINTRO_TEST_WINDOW_CARDS:
                kept.append(pairing)
        if len(kept) == len(pairings):
            break
        pairings = kept

    paired_item_indexes = list(dict.fromkeys(pair[1] for pair in pairings))
    paired_index_set = set(paired_item_indexes)
    reordered_items = [
        *(items[index] for index in paired_item_indexes),
        *(item for index, item in enumerate(items) if index not in paired_index_set),
    ]
    for order, item in enumerate(reordered_items, start=1):
        if item.get("selection_info"):
            item["selection_info"]["order"] = order

    paired_cards = []
    for card, _, sentence_id in pairings:
        paired_card = dict(card)
        paired_card["test_sentence_id"] = sentence_id
        paired_card["max_test_card_distance"] = REINTRO_TEST_WINDOW_CARDS
        paired_cards.append(paired_card)

    return reordered_items, paired_cards


def _with_fallbacks(
    db: Session,
    session_id: str,
    due_lemma_ids: set[int],
    stability_map: dict[int, float],
    total_due: int,
    items: list[dict],
    limit: int,
    covered_ids: set[int] | None = None,
    reintro_cards: list[dict] | None = None,
    knowledge_by_id: dict[int, UserLemmaKnowledge] | None = None,
    all_knowledge: list | None = None,
    base_item_count: int | None = None,
    mode: str = "reading",
    allow_intro_mutations: bool = True,
    selector_policy: str = SELECTOR_POLICY_RECOVERY,
) -> dict:
    """Fill undersized sessions using pre-generated sentences (DB queries only).

    No LLM calls — all sentence generation happens in background via
    warm_sentence_cache() and the cron. This keeps session build <1s.
    """
    import logging
    logger = logging.getLogger(__name__)

    if covered_ids is None:
        covered_ids = set()
    if knowledge_by_id is None:
        knowledge_by_id = {}

    uncovered = due_lemma_ids - covered_ids
    if uncovered:
        logger.info(f"{len(uncovered)} uncovered words — warm_sentence_cache will generate for next session")

    session_unit_count = max(len(items), base_item_count or 0)

    # Fill phase — ALWAYS runs when session is undersized.
    # Uses pre-generated sentences only (fast DB queries, no LLM).
    if allow_intro_mutations and session_unit_count < limit:
        logger.info(
            f"Fill phase: session has {len(items)} cards / {session_unit_count} sentence-units out of {limit}"
        )
        try:
            now = datetime.now(timezone.utc)
            fill_ids = _auto_introduce_words(
                db, limit - session_unit_count, knowledge_by_id, now,
                skip_material_gen=True,
            )
            if fill_ids:
                logger.info(f"Fill phase: introduced {len(fill_ids)} new words")
                for lid in fill_ids:
                    stability_map[lid] = 0.1
                    ulk = (
                        db.query(UserLemmaKnowledge)
                        .filter(UserLemmaKnowledge.lemma_id == lid)
                        .first()
                    )
                    if ulk:
                        knowledge_by_id[lid] = ulk

                fill_due = set(fill_ids)
                remaining_cap = limit - session_unit_count
                if remaining_cap > 0:
                    fill_items = _find_pregenerated_sentences_for_words(
                        db, fill_due, stability_map, knowledge_by_id,
                        all_knowledge or [], remaining_cap, mode=mode,
                    )
                    for fi in fill_items:
                        if fi.get("selection_info"):
                            fi["selection_info"]["reason"] = "fill_intro"
                            fi["selection_info"]["word_reason"] = "Auto-introduced to fill session"
                    items.extend(fill_items)
                    session_unit_count += len(fill_items)
                    for fi in fill_items:
                        covered_ids.add(fi["primary_lemma_id"])
        except Exception:
            logger.exception("Fill phase failed, continuing with existing items")
            db.rollback()

    # Almost-due backfill: if session is still severely undersized after fill,
    # pull in words closest to their due date so the learner isn't stuck with
    # a near-empty session.
    if session_unit_count < MIN_SESSION_SENTENCES:
        try:
            from app.services.cohort_service import get_focus_cohort
            cohort = get_focus_cohort(db)
            now = datetime.now(timezone.utc)
            already_covered = {item.get("primary_lemma_id") for item in items if item.get("primary_lemma_id")}
            almost_due: list[tuple[int, datetime]] = []
            for k in (all_knowledge or []):
                if k.lemma_id in already_covered or k.lemma_id in due_lemma_ids:
                    continue
                if k.knowledge_state in ("known", "learning", "lapsed") and k.fsrs_card_json:
                    due_dt = _get_due_dt(k)
                    if due_dt:
                        almost_due.append((k.lemma_id, due_dt))
                elif k.knowledge_state == "acquiring" and k.acquisition_next_due:
                    acq_due = k.acquisition_next_due
                    if acq_due.tzinfo is None:
                        acq_due = acq_due.replace(tzinfo=timezone.utc)
                    almost_due.append((k.lemma_id, acq_due))
            almost_due.sort(key=lambda x: x[1])
            preview_ids = {lid for lid, _ in almost_due[:limit * 3]} & cohort
            if preview_ids:
                remaining_cap = limit - session_unit_count
                for lid in preview_ids:
                    if lid not in stability_map:
                        k = knowledge_by_id.get(lid)
                        if k:
                            stability_map[lid] = _get_stability(k) if k.fsrs_card_json else 0.1
                fill_items = _find_pregenerated_sentences_for_words(
                    db, preview_ids, stability_map, knowledge_by_id,
                    all_knowledge or [], remaining_cap, mode=mode,
                )
                for fi in fill_items:
                    if fi.get("selection_info"):
                        fi["selection_info"]["reason"] = "almost_due_fill"
                        fi["selection_info"]["word_reason"] = "Almost due — filling undersized session"
                items.extend(fill_items)
                session_unit_count += len(fill_items)
                for fi in fill_items:
                    covered_ids.add(fi["primary_lemma_id"])
                if fill_items:
                    logger.info(f"Almost-due backfill: added {len(fill_items)} sentences (session was {len(items) - len(fill_items)}/{limit})")
        except Exception:
            logger.exception("Almost-due backfill failed")
            db.rollback()

    # A prefetched response is consumed cache-first on app mount/resume. Keep
    # it pedagogically safe without reserving learning state: if a card contains
    # a cold word the live path would promote and teach before the sentence,
    # omit that whole card. An empty speculative response is fine; online cache
    # loading falls through to a fresh, mutating build.
    if not allow_intro_mutations and items:
        speculative_eligible_ids = _session_intro_eligible_lemma_ids(db, items)
        cold_ids = _session_words_needing_intro_state(
            db, speculative_eligible_ids, knowledge_by_id
        )
        if cold_ids:
            before = len(items)
            items = [
                item for item in items
                if not _item_contains_any_lemma(item, cold_ids)
            ]
            covered_ids = _covered_due_ids_from_items(items, due_lemma_ids)
            for order, item in enumerate(items, start=1):
                if item.get("selection_info"):
                    item["selection_info"]["order"] = order
            kept_lemma_ids = _session_intro_eligible_lemma_ids(db, items)
            reintro_cards = [
                card for card in (reintro_cards or [])
                if card.get("lemma_id") in kept_lemma_ids
            ]
            logger.info(
                "Speculative build omitted %d cold-containing cards",
                before - len(items),
            )

    # A reintro without a nearby retrieval attempt is just repeated teaching.
    # Pair only against an exact due-word test in the final returned session,
    # and reserve those sentence cards at the front of the sentence flow.
    items, reintro_cards = _reserve_reintro_tests(items, reintro_cards)

    # Check for un-introduced grammar features in session sentences. Passage
    # cards carry multiple sentence IDs behind one review card.
    sentence_ids_in_session: list[int] = []
    for item in items:
        ids = item.get("sentence_ids") or (
            [item["sentence_id"]] if item.get("sentence_id") else []
        )
        for sid in ids:
            if sid not in sentence_ids_in_session:
                sentence_ids_in_session.append(sid)
    grammar_intro_needed: list[str] = []
    if sentence_ids_in_session:
        from app.services.grammar_lesson_service import get_unintroduced_features_for_session
        grammar_intro_needed = get_unintroduced_features_for_session(db, sentence_ids_in_session)

    # Also check for confused features that need resurfacing
    grammar_refresher_needed: list[str] = []
    from app.services.grammar_lesson_service import get_confused_features
    confused = get_confused_features(db)
    grammar_refresher_needed = [f["feature_key"] for f in confused]

    # Build intro cards for new words and rescue cards for stuck words. This
    # scans every non-function word in the returned session, not just primary
    # due words, because collateral words earn review credit too.
    intro_eligible_ids = _session_intro_eligible_lemma_ids(db, items)
    intro_state_promoted = False
    if allow_intro_mutations:
        intro_state_promoted = _ensure_session_words_have_intro_state(
            db, intro_eligible_ids, knowledge_by_id
        )
    experiment_intro_cards = _build_intro_cards(
        db,
        knowledge_by_id,
        intro_eligible_ids,
        trigger_background_enrichment=allow_intro_mutations,
    )
    if intro_state_promoted:
        db.commit()

    reason_counts: dict[str, int] = {}
    base_due_ids: set[int] = set()
    total_due_ids: set[int] = set()
    acquisition_due_ids: set[int] = set()
    maintenance_due_ids: set[int] = set()
    all_presented_word_ids: set[int] = set()
    for item in items:
        selection_info = item.get("selection_info") or {}
        reason = selection_info.get("reason") or "unknown"
        reason_counts[reason] = reason_counts.get(reason, 0) + 1
        item_due_ids = set(selection_info.get("due_lemma_ids") or [])
        total_due_ids.update(item_due_ids)
        if reason != "acquisition_repeat":
            base_due_ids.update(item_due_ids)
        for word in item.get("words") or []:
            effective_id = word.get("canonical_lemma_id") or word.get("lemma_id")
            if effective_id:
                all_presented_word_ids.add(effective_id)
            if not word.get("is_due") or not effective_id:
                continue
            if word.get("knowledge_state") == "acquiring":
                acquisition_due_ids.add(effective_id)
            else:
                maintenance_due_ids.add(effective_id)
    acquisition_repeat_cards = reason_counts.get("acquisition_repeat", 0)
    selection_diagnostics = {
        "learning_policy_version": active_learning_policy_version(),
        "low_energy_maintenance_enabled": low_energy_maintenance_enabled(),
        "daily_intro_cap": DAILY_AUTO_INTRO_TARGET,
        "max_due_words_per_sentence_card": (
            MAX_DUE_WORDS_PER_SENTENCE_CARD
            if low_energy_maintenance_enabled()
            else None
        ),
        "trivial_collateral_retrievability": (
            TRIVIAL_COLLATERAL_RETRIEVABILITY
            if low_energy_maintenance_enabled()
            else None
        ),
        "selector_policy": selector_policy,
        "base_card_count": len(items) - acquisition_repeat_cards,
        "acquisition_repeat_card_count": acquisition_repeat_cards,
        "returned_card_count": len(items),
        "base_distinct_due_words": len(base_due_ids),
        "total_distinct_due_words": len(total_due_ids),
        "acquisition_due_words": len(acquisition_due_ids),
        "maintenance_due_words": len(maintenance_due_ids),
        "distinct_all_words_presented": len(all_presented_word_ids),
        "established_lapse_recovery_cards": reason_counts.get(
            "established_lapse_recovery_v1",
            0,
        ),
        "confusion_context_rescue_cards": reason_counts.get(
            "confusion_context_rescue_v1",
            0,
        ),
        "missed_word_recovery_cards": reason_counts.get(
            "missed_word_recovery_v1",
            0,
        ),
        "acquiring_reserved_cards": reason_counts.get(
            "acquiring_reserved_v1",
            0,
        ),
        "max_due_words_on_card": max(
            (
                len(
                    (item.get("selection_info") or {}).get(
                        "actionable_due_lemma_ids"
                    )
                    or (item.get("selection_info") or {}).get("due_lemma_ids")
                    or []
                )
                for item in items
            ),
            default=0,
        ),
        "cards_over_due_density_cap": sum(
            1
            for item in items
            if len(
                (item.get("selection_info") or {}).get(
                    "actionable_due_lemma_ids"
                )
                or (item.get("selection_info") or {}).get("due_lemma_ids")
                or []
            )
            > MAX_DUE_WORDS_PER_SENTENCE_CARD
        ),
        "selection_reason_counts": dict(sorted(reason_counts.items())),
    }

    return {
        "session_id": session_id,
        "items": items,
        "total_due_words": total_due,
        "covered_due_words": len(covered_ids),
        "intro_candidates": [],  # deprecated: auto-introduction via sentences now
        "reintro_cards": reintro_cards or [],
        "experiment_intro_cards": experiment_intro_cards,
        "grammar_intro_needed": grammar_intro_needed,
        "grammar_refresher_needed": grammar_refresher_needed,
        "selection_diagnostics": selection_diagnostics,
    }


def _order_session(
    selected: list[SentenceCandidate],
    stability_map: dict[int, float],
) -> list[SentenceCandidate]:
    """Order sentences: easy bookends, hard in the middle."""
    if len(selected) <= 2:
        return selected

    def min_due_stability(c: SentenceCandidate) -> float:
        due_stabs = [stability_map.get(lid, 0.0) for lid in c.due_words_covered]
        return min(due_stabs) if due_stabs else 0.0

    sorted_by_difficulty = sorted(selected, key=min_due_stability, reverse=True)

    start = [sorted_by_difficulty[0]]
    end = [sorted_by_difficulty[1]] if len(sorted_by_difficulty) > 1 else []
    middle = sorted_by_difficulty[2:]

    return start + middle + end
