"""Acquisition system — Leitner 3-box for newly introduced words.

Words go through three acquisition boxes before graduating to FSRS:
  Box 1: 4-hour interval (within-session advancement allowed)
  Box 2: 1-day interval (must be due before advancing)
  Box 3: 3-day interval (must be due before graduating)

Box 1→2 is "encoding" — allowed within a single session for initial repetition,
except when the review is still inside the intro-card working-memory window.
Box 2→3 and 3→graduation enforce real inter-session spacing (sleep consolidation).

Graduation is tiered (2026-03-03), with a feature-flagged distributed-day guard:
  - First correct review (times_seen was 0, rating >= 3) → graduate immediately
    with the guard off; otherwise advance to Box 2 for next-day confirmation
  - Distributed confirmation: a second-day success at >=80% accuracy → graduate
  - Elapsed-interval (Tier E): correct review after >= 3 days real gap → any box
  - Perfect accuracy (100%) + 3+ reviews → graduate from any box
  - High accuracy (≥80%) + 4+ reviews + box ≥ 2 → graduate
  - Standard: box >= 3 + times_seen >= 5 + accuracy >= 60% + 2 calendar days

2026-02-14: Added due-date gating for box 2+ and calendar-day graduation check.
2026-03-03: Added tiered graduation — first-correct instant grad + relaxed criteria.
2026-07-08: Added Tier E (elapsed-interval) — a long real retention interval is
            direct proof of consolidation the fixed Leitner intervals discarded.
2026-07-31: Added the distributed-day guard to replace same-day early graduation
            with one confirmation on a later UTC day.
"""

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.services.attention_policy import maintenance_clause, is_maintained
from app.models import Lemma, ReviewLog, Root, UserLemmaKnowledge
from app.services.fsrs_service import (
    FSRS_SCHEDULER_POLICY_VERSION,
    STATE_MAP,
    create_new_card,
    parse_json_column,
    standard_scheduler,
)
from app.services.interaction_logger import log_interaction
from app.services.learning_policy import (
    active_daily_intro_cap,
    active_recovery_ladder,
    low_energy_maintenance_enabled,
)

logger = logging.getLogger(__name__)

BOX_INTERVALS = {
    1: timedelta(hours=4),
    2: timedelta(days=1),
    3: timedelta(days=3),
}

GRADUATION_MIN_REVIEWS = 5
GRADUATION_MIN_ACCURACY = 0.60
GRADUATION_MIN_CALENDAR_DAYS = 2
ROOT_SIBLING_THRESHOLD = 2  # known root siblings needed for Easy graduation boost
PRACTICED_NAME_CATEGORY = "practiced_name"  # names entered by pre-read
# Tier-0 (first-correct) instant graduation must NOT fire when the intro card
# was shown moments ago — that's working memory, not learning. Require this
# much elapsed time since the intro card before allowing fast-grad.
FAST_GRAD_INTRO_GAP = timedelta(minutes=10)
# Correct reviews inside the intro-card gap count for exposure/accuracy, but
# should stay in Box 1 and come back soon instead of proving consolidation.
FAST_INTRO_RETRY_INTERVAL = timedelta(minutes=30)
# Tier E (elapsed-interval) graduation: a correct review after at least this much
# real elapsed time since the previous review demonstrates durable retention that
# already exceeds a fresh graduate's initial FSRS stability (S₀(Good) ≈ 2.3d) and
# the deepest Leitner rung (Box 3 = 3d). The fixed box intervals otherwise discard
# this signal; FSRS's whole premise is that surviving a long interval is high-value
# evidence, so a word recognized after this long graduates straight to FSRS.
ELAPSED_GRADUATION_MIN_INTERVAL = timedelta(days=3)
# Rapid re-exposure re-test (2026-07-25): a correct bare-recall quiz answer
# (checkpoint / wrap-up card) within this gap of a rating-1 failure is
# working memory, not consolidation — it clears the short retry due-date but
# must not advance a box, graduate, or feed accuracy-tier graduation.
RETEST_CREDIT_GAP = timedelta(minutes=30)
# Explicit analysis boundary for graduation evidence written by this service.
# Version 2 adds the rating>=3 graduation success gate and prospective evidence
# fields; older rows are intentionally left unstamped rather than backfilled.
ACQUISITION_GRADUATION_POLICY_VERSION = 2
DISTRIBUTED_DAY_GRADUATION_POLICY_VERSION = 1
DISTRIBUTED_DAY_GRADUATION_ENV = "ALIF_DISTRIBUTED_DAY_GRADUATION"
# First explicit boundary for the FSRS card created at graduation. Version 1
# aligns root-boost Easy intervals with the active production retention policy.
FSRS_GRADUATION_INITIALIZATION_POLICY_VERSION = 1
MIXED_UP_TOTAL_LAPSE_VERSION = "mixed_up_total_lapse_v1"


def _quiz_retest_after_failure(
    db: Session, lemma_id: int, now: datetime, review_mode: str, rating_int: int
) -> bool:
    """True when a correct quiz-mode review lands within RETEST_CREDIT_GAP
    of the lemma's most recent rating-1 review."""
    if review_mode != "quiz" or rating_int < 3:
        return False
    from app.services.form_recovery_service import is_form_recovery_protected_log

    last_fail_log = next((
        row
        for row in db.query(ReviewLog)
        .filter(ReviewLog.lemma_id == lemma_id, ReviewLog.rating == 1)
        .order_by(ReviewLog.reviewed_at.desc())
        .all()
        if not is_form_recovery_protected_log(row)
    ), None)
    if not last_fail_log or last_fail_log.reviewed_at is None:
        return False
    failed_at = last_fail_log.reviewed_at
    if failed_at.tzinfo is None:
        failed_at = failed_at.replace(tzinfo=timezone.utc)
    return timedelta(0) <= now - failed_at < RETEST_CREDIT_GAP


def _intro_shown_recently(ulk: UserLemmaKnowledge, now: datetime) -> bool:
    intro_shown = ulk.experiment_intro_shown_at
    if intro_shown is None:
        return False
    if intro_shown.tzinfo is None:
        intro_shown = intro_shown.replace(tzinfo=timezone.utc)
    gap = now - intro_shown
    return timedelta(0) <= gap < FAST_GRAD_INTRO_GAP


def distributed_day_graduation_enabled() -> bool:
    """Whether early graduation requires a success on a second UTC day."""
    return os.environ.get(
        DISTRIBUTED_DAY_GRADUATION_ENV, "0"
    ).strip().lower() in {"1", "true", "yes", "on"}


def _reviews_span_calendar_days(
    db: Session,
    lemma_id: int,
    min_days: int,
    include_at: datetime | None = None,
    successful_only: bool = False,
) -> bool:
    """Check whether acquisition evidence spans N distinct UTC calendar days."""
    query = db.query(ReviewLog.reviewed_at).filter(
        ReviewLog.lemma_id == lemma_id,
        ReviewLog.is_acquisition == True,  # noqa: E712
    )
    if successful_only:
        query = query.filter(ReviewLog.rating >= 3)
    reviews = query.all()
    dates = set()
    for (reviewed_at,) in reviews:
        if reviewed_at:
            dt = reviewed_at
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dates.add(dt.date())
    if include_at is not None:
        current = include_at
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        dates.add(current.astimezone(timezone.utc).date())
    return len(dates) >= min_days


# During the low-energy maintenance trial, healthy days admit at most two new
# words. Recovery days still require earned practice and admit 0/1/2 rather
# than the legacy 0/8/30. The master flag is evaluated at process start; a
# restart with it disabled restores the complete legacy ladder.
DAILY_INTRO_CAP = active_daily_intro_cap()
ACQUISITION_EPISODE_NEW = "new"
ACQUISITION_EPISODE_LEECH_REINTRO = "leech_reintro"
_ACQUISITION_EPISODE_KINDS = {
    ACQUISITION_EPISODE_NEW,
    ACQUISITION_EPISODE_LEECH_REINTRO,
}

# Recovery-mode intro budget. The original accuracy-gated 0/8/30 ladder remains
# available when the experiment is disabled. The low-energy trial changes only
# the earned amounts to 0/1/2; triggers and evidence rules stay unchanged.
RECOVERY_BOX1_UNREVIEWED_LIMIT = 5
# Maintenance v1.1: leech reintroduction may fill Box 1 only below the true-new
# trigger, so restarting old words can never by itself close new-word intake.
RECOVERY_BOX1_REINTRO_OCCUPANCY_LIMIT = RECOVERY_BOX1_UNREVIEWED_LIMIT - 1
# Maintenance v1.1: a due Box-1 word the selector has not served through this
# many learner-active UTC days stops counting as intake-blocking debt.
RECOVERY_BOX1_UNSERVED_ACTIVE_DAYS = 7
RECOVERY_BOX2_DUE_LIMIT = 30
RECOVERY_FSRS_MAIN_DUE_LIMIT = 750
# Novel sprint (2026-10-04): the earned ladder shortens to 20/60 cards with a
# mid budget of 4 and a full budget of 8; see learning_policy.active_recovery_ladder.
(
    RECOVERY_MIN_SENTENCES_FOR_ANY_INTRO,
    RECOVERY_MIN_SENTENCES_FOR_FULL_BUDGET,
    RECOVERY_MID_INTRO_BUDGET,
) = active_recovery_ladder()
RECOVERY_LOW_ACCURACY_FLOOR = 0.80
RECOVERY_GOOD_ACCURACY_FLOOR = 0.85
RECOVERY_FULL_INTRO_BUDGET = DAILY_INTRO_CAP
_FSRS_DUE_CACHE_TTL = timedelta(seconds=5)
_FSRS_DUE_CACHE_KEY = "alif_main_fsrs_due_count"


def true_new_acquisition_episode_filter():
    """SQL predicate for acquisition starts that consume new-word budget.

    New writes carry an explicit episode kind. Historical rows predate that
    column, so NULL episodes count as new unless their legacy ``source`` says
    they were a leech reintroduction. ``leech_count`` is intentionally not a
    fallback: the first suspension increments it while
    ``acquisition_started_at`` still identifies the original new episode.
    """
    return or_(
        UserLemmaKnowledge.acquisition_episode_kind == ACQUISITION_EPISODE_NEW,
        and_(
            UserLemmaKnowledge.acquisition_episode_kind.is_(None),
            or_(
                UserLemmaKnowledge.source.is_(None),
                UserLemmaKnowledge.source != ACQUISITION_EPISODE_LEECH_REINTRO,
            ),
        ),
    )


def _daily_intro_count(db: Session, today_start: datetime) -> int:
    """Count today's acquisitions that count toward the daily cap.

    Leech reintroduction episodes are excluded even when their meaningful
    source provenance (for example ``book``) is preserved.
    """
    return (
        db.query(UserLemmaKnowledge)
        .filter(
            UserLemmaKnowledge.acquisition_started_at >= today_start,
            true_new_acquisition_episode_filter(),
        )
        .count()
    )


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=timezone.utc)


def _box1_backlog_rows(
    db: Session, now: datetime
) -> list[tuple[int | None, datetime | None]]:
    """Return (times_seen, next_due) for Box-1 rows that can occupy practice.

    Shared by the recovery trigger and reintroduction occupancy so both apply
    the same inert, backoff, and unserved exclusions.
    """
    rows = [
        (times_seen, _as_utc(next_due))
        for times_seen, next_due in (
            db.query(
                UserLemmaKnowledge.times_seen,
                UserLemmaKnowledge.acquisition_next_due,
            )
            .join(Lemma, Lemma.lemma_id == UserLemmaKnowledge.lemma_id)
            .filter(
                maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring",
                UserLemmaKnowledge.acquisition_box == 1,
                Lemma.word_category.is_(None)
                | Lemma.word_category.notin_(["proper_name", "onomatopoeia"]),
                UserLemmaKnowledge.generation_backoff_until.is_(None)
                | (UserLemmaKnowledge.generation_backoff_until <= now),
            )
            .all()
        )
    ]
    if not low_energy_maintenance_enabled():
        return rows

    # Seven active days need at least seven calendar dates since the due date.
    long_overdue = [
        next_due
        for _times_seen, next_due in rows
        if next_due is not None
        and (now.date() - next_due.date()).days
        >= RECOVERY_BOX1_UNSERVED_ACTIVE_DAYS - 1
    ]
    if not long_overdue:
        return rows
    latest_card_by_day = [
        _as_utc(latest)
        for _day, latest in (
            db.query(
                func.date(ReviewLog.reviewed_at),
                func.max(ReviewLog.reviewed_at),
            )
            .filter(
                ReviewLog.reviewed_at >= min(long_overdue).replace(tzinfo=None),
                ReviewLog.review_mode == "reading",
                ReviewLog.credit_type == "primary",
            )
            .group_by(func.date(ReviewLog.reviewed_at))
            .all()
        )
    ]

    def unserved(next_due: datetime | None) -> bool:
        if next_due is None or next_due > now:
            return False
        active_days = sum(1 for latest in latest_card_by_day if latest >= next_due)
        return active_days >= RECOVERY_BOX1_UNSERVED_ACTIVE_DAYS

    return [row for row in rows if not unserved(row[1])]


def _box1_reintro_occupancy(db: Session, now: datetime) -> int:
    """Box-1 rows that already hold a practice place, due or not.

    Reintroduced rows first fall due four hours after admission, so the
    actionable count cannot bound repeated same-day admission passes.
    """
    return len(_box1_backlog_rows(db, now))


def _recovery_backlog_counts(db: Session, now: datetime) -> tuple[int, int]:
    """Return (actionable/protected box-1 count, due box-2 count).

    Both counts measure practice debt that should block further intake. New,
    never-reviewed Box-1 words stay protected even before their first due time;
    previously-seen Box-1 words count only when actionable. Words the session
    pipeline can never serve are excluded — otherwise they pin recovery mode
    permanently (2026-06-10: 2 proper-name rows stuck since May 4 plus 4
    generation-backed-off words held the box-1 count over the trigger limit
    for weeks, capping daily intros at the earned-recovery budget):

    - inert word categories (proper_name/onomatopoeia) are filtered out of
      word selection and earn no review credit, so they can never advance;
    - words inside a generation backoff window have no sentence and cannot
      get one until the backoff expires (box-1 only: box-2 words were already
      served at least once, so their debt is real even while backed off);
    - under maintenance, due words left unserved through
      RECOVERY_BOX1_UNSERVED_ACTIVE_DAYS learner-active days (2026-09-17: five
      such words, one due since June, held intake at zero while still
      selectable).
    """
    inert_or_null_category = Lemma.word_category.is_(None) | Lemma.word_category.notin_(
        ["proper_name", "onomatopoeia"]
    )
    box1_actionable = sum(
        1
        for times_seen, next_due in _box1_backlog_rows(db, now)
        # Never-reviewed words stay protected even before their first due
        # time. Previously-seen Box-1 words count once they are due; this is
        # where failed/reintroduced leeches otherwise disappeared from the
        # recovery trigger.
        if not times_seen or (next_due is not None and next_due <= now)
    )
    box2_due = (
        db.query(UserLemmaKnowledge)
        .join(Lemma, Lemma.lemma_id == UserLemmaKnowledge.lemma_id)
        .filter(
            maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring",
            UserLemmaKnowledge.acquisition_box == 2,
            UserLemmaKnowledge.acquisition_next_due <= now,
            inert_or_null_category,
        )
        .count()
    )
    return box1_actionable, box2_due


def _main_fsrs_due_count(db: Session, now: datetime) -> int:
    """Count actionable main-lane FSRS debt for sustained-break recovery.

    The threshold intentionally uses the same lane classifier as session
    building, rather than raw API due counts that include suspended, inert, and
    slow-lane artifact rows. Production checkpoints put normal active-day debt
    at 343–439 (observed high 576), about two sparse days at 672, and a five-day
    break at 806. The 750 trigger therefore catches a real hiatus without
    turning ordinary maintenance into permanent recovery mode.
    """
    cached = db.info.get(_FSRS_DUE_CACHE_KEY)
    if cached:
        cached_at, cached_count = cached
        if timedelta(0) <= now - cached_at <= _FSRS_DUE_CACHE_TTL:
            return cached_count

    from app.services.frequency_lanes import due_lane_snapshot
    snapshot = due_lane_snapshot(db, now)
    due_ids = snapshot.main_due_ids & snapshot.fsrs_due_ids
    inert_ids: set[int] = set()
    overshadowed_variants: set[int] = set()
    if due_ids:
        from app.services.canonical_resolution import resolve_canonical_via_map

        lemma_rows = db.query(
            Lemma.lemma_id,
            Lemma.canonical_lemma_id,
            Lemma.word_category,
        ).all()
        canonical_by_id = {
            lemma_id: canonical_id
            for lemma_id, canonical_id, _category in lemma_rows
        }
        inert_ids = {
            lemma_id
            for lemma_id, _canonical_id, category in lemma_rows
            if lemma_id in due_ids and category in {"proper_name", "onomatopoeia"}
        }
        canonical_targets = {
            lemma_id: resolve_canonical_via_map(lemma_id, canonical_by_id)
            for lemma_id in due_ids
        }
        target_ids = {
            target_id
            for lemma_id, target_id in canonical_targets.items()
            if target_id != lemma_id
        }
        canonical_states = {
            lemma_id: state
            for lemma_id, state in db.query(
                UserLemmaKnowledge.lemma_id,
                UserLemmaKnowledge.knowledge_state,
            ).filter(UserLemmaKnowledge.lemma_id.in_(target_ids)).all()
        } if target_ids else {}
        overshadowed_variants = {
            lemma_id
            for lemma_id, target_id in canonical_targets.items()
            if target_id != lemma_id
            and canonical_states.get(target_id) in {"known", "learning"}
        }
    count = len(due_ids - inert_ids - overshadowed_variants)
    # One review request can promote several collateral/cold words. Those
    # promotions do not create FSRS debt, so reparsing every active card for
    # each start only adds latency. A short session-local cache collapses that
    # burst while expiring quickly for long-lived script sessions.
    db.info[_FSRS_DUE_CACHE_KEY] = (now, count)
    return count


def _primary_reading_reviews_today(db: Session, today_start: datetime) -> list[ReviewLog]:
    """Primary reading answers today — the earn-in unit for recovery intros.

    One primary reading ReviewLog corresponds to one answered reading card.
    SentenceReviewLog cannot be used as the unit: a single passage answer
    writes one child row per sentence, and collateral ReviewLogs inflate both
    volume and accuracy without testing the card's retrieval target.
    """
    return (
        db.query(ReviewLog)
        .filter(
            ReviewLog.reviewed_at >= today_start,
            ReviewLog.review_mode == "reading",
            ReviewLog.credit_type == "primary",
        )
        .all()
    )


def recovery_status(db: Session, now: datetime | None = None) -> dict:
    """Read-only snapshot of the recovery-gate state for the stats panel.

    Companion to _recovery_mode_intro_budget: the same counts and thresholds
    that gate intake, plus the earn-in progress numbers, so the learner can see
    how far the backlog is from re-opening intros and leech reintroduction.
    """
    from app.services.leech_service import leech_reintro_box1_admission_limit

    if now is None:
        now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    box1_actionable, box2_due = _recovery_backlog_counts(db, now)
    # Reintroduction is gated on occupancy under maintenance, which can exceed
    # the actionable count; report the load its own limit is compared against.
    box1_reintro_load = (
        _box1_reintro_occupancy(db, now)
        if low_energy_maintenance_enabled()
        else box1_actionable
    )
    main_fsrs_due = _main_fsrs_due_count(db, now)
    active = (
        box1_actionable >= RECOVERY_BOX1_UNREVIEWED_LIMIT
        or box2_due >= RECOVERY_BOX2_DUE_LIMIT
        or main_fsrs_due >= RECOVERY_FSRS_MAIN_DUE_LIMIT
    )
    intro_budget_today = _recovery_mode_intro_budget(db, now, today_start)
    intros_used_today = _daily_intro_count(db, today_start)

    primary = _primary_reading_reviews_today(db, today_start)
    reading_cards_today = len(primary)
    primary_accuracy_today = (
        round(sum(1 for r in primary if r.rating >= 3) / reading_cards_today * 100, 1)
        if reading_cards_today >= 10
        else None
    )

    return {
        "active": active,
        "box1_actionable": box1_actionable,
        "box1_trigger_limit": RECOVERY_BOX1_UNREVIEWED_LIMIT,
        "box1_reintro_load": box1_reintro_load,
        "box1_reintro_admission_limit": leech_reintro_box1_admission_limit(),
        "box2_due": box2_due,
        "box2_limit": RECOVERY_BOX2_DUE_LIMIT,
        "main_fsrs_due": main_fsrs_due,
        "main_fsrs_limit": RECOVERY_FSRS_MAIN_DUE_LIMIT,
        "intro_budget_today": intro_budget_today,
        "intros_used_today": intros_used_today,
        "reading_cards_today": reading_cards_today,
        "reading_cards_for_any_intro": RECOVERY_MIN_SENTENCES_FOR_ANY_INTRO,
        "reading_cards_for_full_budget": RECOVERY_MIN_SENTENCES_FOR_FULL_BUDGET,
        "primary_accuracy_today": primary_accuracy_today,
    }


def _recovery_mode_intro_budget(db: Session, now: datetime, today_start: datetime) -> int:
    """Return the effective daily intro budget under acquisition overload.

    When Box 1/2 debt is normal, this returns DAILY_INTRO_CAP so the normal
    aggressive learning path is unchanged. When the pipeline is overloaded,
    new words must be earned by same-day sentence practice and accuracy.
    """
    box1_actionable, box2_due = _recovery_backlog_counts(db, now)
    overloaded = (
        box1_actionable >= RECOVERY_BOX1_UNREVIEWED_LIMIT
        or box2_due >= RECOVERY_BOX2_DUE_LIMIT
    )
    # Acquisition debt is much cheaper to count and already establishes
    # recovery mode on most overloaded days. Only scan/parse all FSRS cards
    # when the acquisition boxes themselves are healthy.
    if not overloaded:
        main_fsrs_due = _main_fsrs_due_count(db, now)
        overloaded = main_fsrs_due >= RECOVERY_FSRS_MAIN_DUE_LIMIT
    from app.services import intake_sprint
    sprint = intake_sprint.active(db, now)
    if not overloaded:
        return 10 if sprint else DAILY_INTRO_CAP

    primary_reading_reviews = _primary_reading_reviews_today(db, today_start)
    reading_cards_today = len(primary_reading_reviews)

    accuracy = None
    if len(primary_reading_reviews) >= 10:
        accuracy = (
            sum(1 for r in primary_reading_reviews if r.rating >= 3)
            / len(primary_reading_reviews)
        )
        if accuracy < RECOVERY_LOW_ACCURACY_FLOOR:
            return 0

    if reading_cards_today < RECOVERY_MIN_SENTENCES_FOR_ANY_INTRO:
        return 2 if sprint else 0
    mid = 6 if sprint else RECOVERY_MID_INTRO_BUDGET
    if accuracy is not None and accuracy < RECOVERY_GOOD_ACCURACY_FLOOR:
        return mid
    if reading_cards_today >= RECOVERY_MIN_SENTENCES_FOR_FULL_BUDGET:
        return 10 if sprint else RECOVERY_FULL_INTRO_BUDGET
    return mid


def start_acquisition(
    db: Session,
    lemma_id: int,
    source: str = "study",
    due_immediately: bool = False,
    enforce_daily_cap: bool = True,
    episode_kind: str = ACQUISITION_EPISODE_NEW,
    restart_known: bool = False,
    learner_pick: bool = False,
) -> UserLemmaKnowledge:
    """Start the acquisition process for a word.

    Creates or transitions ULK to acquiring state with box 1.
    If due_immediately=True, word is due right now (for auto-intro in current session).
    Otherwise, first review is due after BOX_INTERVALS[1] (4 hours).

    When enforce_daily_cap is True (default) and the daily cap is hit, the
    word is left in (or created in) `encountered` state instead of being
    promoted. Callers must check `ulk.knowledge_state == "acquiring"` if
    they need to behave differently when promotion was deferred.
    ``episode_kind='leech_reintro'`` bypasses the cap because it restarts an
    old word rather than adding vocabulary. ``learner_pick=True`` (passed only by
    the scan and Snap-Add actions, with a source in ``LEARNER_PICK_SOURCES``) also
    bypasses it and skips import staging, by explicit learner decision
    (2026-11-15); it still counts as net-new intake. Later promotions of the
    same word through other paths keep the ordinary budget. ``source='leech_reintro'`` remains
    accepted as a compatibility shim for legacy callers, but is not written as
    provenance for a new row.
    """
    from app.services.canonical_resolution import resolve_canonical_lemma_id

    # Variants must never get their own scheduling rows; redirect to canonical.
    canonical_id = resolve_canonical_lemma_id(db, lemma_id)
    if canonical_id != lemma_id:
        logger.info(
            "start_acquisition redirecting variant %s → canonical %s (source=%r)",
            lemma_id, canonical_id, source,
        )
        lemma_id = canonical_id

    if source == ACQUISITION_EPISODE_LEECH_REINTRO:
        # Compatibility for old callers while provenance and episode semantics
        # migrate to separate fields.
        episode_kind = ACQUISITION_EPISODE_LEECH_REINTRO
    if episode_kind not in _ACQUISITION_EPISODE_KINDS:
        raise ValueError(f"Unsupported acquisition episode kind: {episode_kind!r}")

    now = datetime.now(timezone.utc)
    next_due = now if due_immediately else now + BOX_INTERVALS[1]

    ulk = (
        db.query(UserLemmaKnowledge)
        .filter(UserLemmaKnowledge.lemma_id == lemma_id)
        .first()
    )

    from app.services.attention_policy import LEARNER_PICK_SOURCES, admit_learner_pick
    if learner_pick and source not in LEARNER_PICK_SOURCES:
        raise ValueError(f"learner_pick requires a learner-pick source, got {source!r}")
    if ulk and not admit_learner_pick(ulk, learner_pick):
        return ulk
    if ulk is None:
        from app.services.attention_policy import STAGED_SOURCES, stage_import
        if source in STAGED_SOURCES and not learner_pick:
            ulk = UserLemmaKnowledge(lemma_id=lemma_id, knowledge_state="encountered", source=source)
            stage_import(db, ulk, source)
            db.add(ulk)
            db.flush()
            return ulk

    # Don't normally demote a known/learning canonical back to acquiring just
    # because a collateral path landed here.  Explicit reader evidence can opt
    # into restarting a presumed-known, cardless word via ``restart_known``.
    if ulk and ulk.knowledge_state in ("known", "learning") and not restart_known:
        return ulk

    # Already acquiring — nothing to do, return as-is (not a new intro).
    if ulk and ulk.knowledge_state == "acquiring":
        return ulk

    cap_hit = False
    if (
        enforce_daily_cap
        and episode_kind != ACQUISITION_EPISODE_LEECH_REINTRO
        and not learner_pick
    ):
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        intro_count = _daily_intro_count(db, today_start)
        effective_daily_cap = _recovery_mode_intro_budget(db, now, today_start)
        if intro_count >= effective_daily_cap:
            from app.services.frequent_intake import admits_new_frequent_word

            cap_hit = not admits_new_frequent_word(db, lemma_id, now)
        if cap_hit:
            logger.info(
                "Daily intro budget (%d/%d) reached; lemma %s stays in encountered "
                "(source=%r, today_count=%d)",
                effective_daily_cap, DAILY_INTRO_CAP, lemma_id, source, intro_count,
            )

    if cap_hit:
        if ulk:
            # Don't promote — keep whatever state it was in (encountered, or other).
            return ulk
        # New unseen word — record it as encountered so it's tracked, but don't
        # consume an intro slot today. It can be promoted on a future day.
        ulk = UserLemmaKnowledge(
            lemma_id=lemma_id,
            knowledge_state="encountered",
            source=source,
            fsrs_card_json=None,
            times_seen=0,
            times_correct=0,
            total_encounters=0,
        )
        db.add(ulk)
        db.flush()
        return ulk

    if ulk:
        # Transition existing record (e.g. from "encountered")
        ulk.knowledge_state = "acquiring"
        ulk.acquisition_box = 1
        ulk.acquisition_next_due = next_due
        ulk.acquisition_started_at = now
        ulk.acquisition_episode_kind = episode_kind
        ulk.entered_acquiring_at = now
        ulk.introduced_at = now
        # Update source: collateral never overrides (weakest mechanism);
        # book/story always win; otherwise keep the more specific existing source.
        _OVERRIDABLE_SOURCES = {None, "study", "encountered", "auto_intro", "collateral", "leech_reintro"}
        _HIGH_PRIORITY_SOURCES = {"book", "story_import", "textbook_scan", "snap", "preread", "duolingo", "frequency_core"}
        if (
            episode_kind != ACQUISITION_EPISODE_LEECH_REINTRO
            and source != "collateral"
            and (not ulk.source or ulk.source in _OVERRIDABLE_SOURCES or source in _HIGH_PRIORITY_SOURCES)
        ):
            ulk.source = source
        ulk.fsrs_card_json = None  # No FSRS card during acquisition
    else:
        ulk = UserLemmaKnowledge(
            lemma_id=lemma_id,
            knowledge_state="acquiring",
            acquisition_box=1,
            acquisition_next_due=next_due,
            acquisition_started_at=now,
            acquisition_episode_kind=episode_kind,
            entered_acquiring_at=now,
            introduced_at=now,
            source=(
                "study"
                if source == ACQUISITION_EPISODE_LEECH_REINTRO
                else source
            ),
            fsrs_card_json=None,
            times_seen=0,
            times_correct=0,
            total_encounters=0,
        )
        db.add(ulk)

    # Intro card for all new words (A/B experiment concluded: card-first wins)
    if ulk.experiment_group is None:
        ulk.experiment_group = "intro_ab_card"

    db.flush()

    # Trigger root/pattern enrichment if this root or pattern now qualifies
    lemma = db.query(Lemma).filter(Lemma.lemma_id == lemma_id).first()
    if lemma:
        if lemma.root_id:
            from app.services.root_enrichment import maybe_enrich_root
            maybe_enrich_root(lemma.root_id, db)
        if lemma.wazn:
            from app.services.pattern_enrichment import maybe_enrich_pattern
            maybe_enrich_pattern(lemma.wazn, db)

    return ulk


def submit_acquisition_review(
    db: Session,
    lemma_id: int,
    rating_int: int,
    response_ms: Optional[int] = None,
    session_id: Optional[str] = None,
    review_mode: str = "reading",
    comprehension_signal: Optional[str] = None,
    client_review_id: Optional[str] = None,
    commit: bool = True,
    was_confused: bool = False,
    effective_rating_int: Optional[int] = None,
    review_metadata: Optional[dict] = None,
) -> dict:
    """Submit a review for a word in the acquisition phase.

    Rating >= 3: advance box (1→2→3), graduate from box 3 if criteria met
    Rating == 2: stay in same box, reset interval, unless validated
                 mixed-up evidence stamps a total-lapse override
    Rating == 1: reset to box 1

    Returns dict with new state info.
    """
    from app.services.canonical_resolution import resolve_canonical_lemma_id
    lemma_id = resolve_canonical_lemma_id(db, lemma_id)
    if client_review_id:
        existing = (
            db.query(ReviewLog)
            .filter(ReviewLog.client_review_id == client_review_id)
            .first()
        )
        if existing:
            ulk = (
                db.query(UserLemmaKnowledge)
                .filter(UserLemmaKnowledge.lemma_id == lemma_id)
                .first()
            )
            return {
                "lemma_id": lemma_id,
                "new_state": ulk.knowledge_state if ulk else "acquiring",
                "acquisition_box": ulk.acquisition_box if ulk else None,
                "next_due": ulk.acquisition_next_due.isoformat() if ulk and ulk.acquisition_next_due else "",
                "duplicate": True,
            }

    now = datetime.now(timezone.utc)

    ulk = (
        db.query(UserLemmaKnowledge)
        .filter(UserLemmaKnowledge.lemma_id == lemma_id)
        .first()
    )
    if ulk and not is_maintained(ulk):
        return {"lemma_id": lemma_id, "new_state": ulk.knowledge_state,
                "next_due": "", "exposure_only": True, "duplicate": False}
    if not ulk or ulk.knowledge_state != "acquiring":
        logger.warning(f"submit_acquisition_review called for non-acquiring lemma {lemma_id}")
        # Fall back to normal FSRS review
        from app.services.fsrs_service import submit_review
        return submit_review(
            db, lemma_id=lemma_id, rating_int=rating_int,
            response_ms=response_ms, session_id=session_id,
            review_mode=review_mode, comprehension_signal=comprehension_signal,
            client_review_id=client_review_id,
            commit=commit,
            was_confused=was_confused,
            effective_rating_int=effective_rating_int,
            review_metadata=review_metadata,
        )

    protected_form_recovery = bool(
        (review_metadata or {}).get("form_recovery_protected")
    )
    mixed_up_total_lapse = bool(
        (review_metadata or {}).get("mixed_up_total_lapse")
    )
    if mixed_up_total_lapse and (
        rating_int != 2
        or protected_form_recovery
        or (review_metadata or {}).get("mixed_up_total_lapse_policy_version")
        != MIXED_UP_TOTAL_LAPSE_VERSION
    ):
        raise ValueError(
            "mixed_up_total_lapse_v1 requires an unprotected product rating 2"
        )
    if effective_rating_int is not None and (
        effective_rating_int != 2 or not protected_form_recovery
    ):
        raise ValueError(
            "Effective acquisition ratings require form_recovery_v1 Hard"
        )
    scheduler_rating_int = 1 if mixed_up_total_lapse else (
        effective_rating_int if effective_rating_int is not None else rating_int
    )
    if scheduler_rating_int not in (1, 2, 3, 4):
        raise ValueError(
            f"Invalid effective acquisition rating: {scheduler_rating_int}"
        )

    old_box = ulk.acquisition_box or 1
    old_times_seen = ulk.times_seen or 0
    old_times_correct = ulk.times_correct or 0
    old_knowledge_state = ulk.knowledge_state
    old_last_reviewed = ulk.last_reviewed  # captured before the update below (Tier E elapsed)
    recent_intro = _intro_shown_recently(ulk, now)
    retest_gate = _quiz_retest_after_failure(
        db, lemma_id, now, review_mode, scheduler_rating_int
    )
    distributed_day_policy = distributed_day_graduation_enabled()
    distributed_days_confirmed = (
        _reviews_span_calendar_days(
            db,
            lemma_id,
            GRADUATION_MIN_CALENDAR_DAYS,
            include_at=now,
            successful_only=True,
        )
        if distributed_day_policy and scheduler_rating_int >= 3
        else False
    )
    early_graduation_blocked = False

    # Update review counts. A guarded re-test success (retest_gate) is pure
    # re-encoding: it enters neither the graduation numerator NOR denominator.
    # Incrementing only times_seen would unfairly depress cumulative accuracy
    # (Tier 1/2 read it); incrementing both would inflate it (conformance v2,
    # 2026-07-25). The event still logs to ReviewLog with
    # fsrs_log_json.retest_credit_blocked and bumps total_encounters.
    if not retest_gate and not protected_form_recovery:
        ulk.times_seen = old_times_seen + 1
        if rating_int >= 3:
            ulk.times_correct = old_times_correct + 1
    ulk.last_reviewed = now
    ulk.total_encounters = (ulk.total_encounters or 0) + 1

    # Determine if word is actually due (for gating box 2+ advancement)
    is_due = True
    if ulk.acquisition_next_due:
        acq_due = ulk.acquisition_next_due
        if acq_due.tzinfo is None:
            acq_due = acq_due.replace(tzinfo=timezone.utc)
        is_due = acq_due <= now

    elapsed_since_last = None
    if old_last_reviewed is not None:
        olr = old_last_reviewed
        if olr.tzinfo is None:
            olr = olr.replace(tzinfo=timezone.utc)
        elapsed_since_last = now - olr

    # Fast-track: first correct review → graduate immediately to FSRS.
    # Skip when the intro card was shown within FAST_GRAD_INTRO_GAP — a
    # correct rating seconds after seeing the card is working memory, not
    # learning, and bypassing acquisition robs the encoding phase.
    graduated = False
    grad_reason: Optional[str] = None
    if old_times_seen == 0 and scheduler_rating_int >= 3:
        if not recent_intro and not retest_gate:
            if distributed_day_policy and not distributed_days_confirmed:
                early_graduation_blocked = True
            else:
                graduated = True
                grad_reason = "first_correct"

    # A practised name is recognised, not learned as vocabulary: one correct
    # answer outside the intro-card gap graduates it, with no second-day
    # confirmation. FSRS keeps reviewing it afterwards.
    if (
        not graduated
        and scheduler_rating_int >= 3
        and not recent_intro
        and not retest_gate
        and not protected_form_recovery
        and db.query(Lemma.word_category).filter(Lemma.lemma_id == lemma_id).scalar()
        == PRACTICED_NAME_CATEGORY
    ):
        graduated = True
        grad_reason = "name_correct"
        early_graduation_blocked = False

    # Box advancement logic
    # Box 1→2: allowed for encoding unless this is intro-card working memory
    # Box 2→3 and graduation: only when due (enforce inter-session spacing)
    if not graduated and scheduler_rating_int >= 3:
        if retest_gate:
            # Correct bare-recall re-test minutes after a failure: count the
            # exposure, clear the 5-min retry due-date, but keep the box —
            # consolidation is proven at the next spaced review, not here.
            ulk.acquisition_box = old_box
            ulk.acquisition_next_due = now + BOX_INTERVALS[old_box]
        elif old_box == 1:
            if recent_intro:
                # Still inside the intro-card working-memory window. Count the
                # correct exposure, but keep the word in encoding instead of
                # promoting it to next-day consolidation.
                ulk.acquisition_box = 1
                ulk.acquisition_next_due = now + FAST_INTRO_RETRY_INTERVAL
            else:
                # Box 1→2: advance once recognition is not just immediate
                # recall of the intro card.
                ulk.acquisition_box = 2
                ulk.acquisition_next_due = now + BOX_INTERVALS[2]
        elif old_box == 2 and is_due:
            # Box 2→3: only when due (1-day interval honored)
            ulk.acquisition_box = 3
            ulk.acquisition_next_due = now + BOX_INTERVALS[3]
        elif old_box >= 3 and is_due:
            # Box 3: stay, reschedule (graduation checked below)
            ulk.acquisition_box = 3
            ulk.acquisition_next_due = now + BOX_INTERVALS[3]
        else:
            # Not due yet — record the review but don't advance box or reset timer
            # This gives within-session exposure credit without bypassing spacing
            pass
    elif scheduler_rating_int == 2:
        # Hard: stay in same box
        if is_due:
            if (ulk.times_correct or 0) == 0:
                ulk.acquisition_next_due = now + timedelta(minutes=10)
            else:
                ulk.acquisition_next_due = now + BOX_INTERVALS[old_box]
        # If not due, don't reset the timer
        ulk.acquisition_box = old_box
    else:
        # Again: reset to box 1 (regardless of due status — failure resets)
        ulk.acquisition_box = 1
        if (ulk.times_correct or 0) == 0:
            ulk.acquisition_next_due = now + timedelta(minutes=5)
        else:
            ulk.acquisition_next_due = now + BOX_INTERVALS[1]
        # Generate/regenerate mnemonic on failure
        from app.services.background_threads import start_daemon
        lemma = db.query(Lemma).filter(Lemma.lemma_id == lemma_id).first()
        has_hooks = lemma and lemma.memory_hooks_json
        if not has_hooks:
            from app.services.memory_hooks import generate_memory_hooks
            start_daemon(generate_memory_hooks, lemma_id)
            logger.info(f"Triggered mnemonic generation for failed acquiring lemma {lemma_id}")
        elif old_box >= 2 or review_mode == "quiz":
            # Had hooks but still failed from box 2+, or missed its word card
            # after seeing the answer again — regenerate with negative example
            from app.services.memory_hooks import regenerate_memory_hooks_premium
            start_daemon(regenerate_memory_hooks_premium, lemma_id)
            logger.info(f"Triggered premium mnemonic regeneration for demoted lemma {lemma_id} (box {old_box}→1)")

    # Tiered graduation: more aggressive for high-accuracy words
    # Tier 1/2: no due-gating — collateral reviews (appearing in sentences for
    # other target words) are legitimate proof of knowledge. Previously all tiers
    # required is_due, which blocked graduation for words getting 80%+ accuracy
    # across many collateral exposures but only one "due" review per 3-day cycle.
    # Tier 3: still requires is_due to enforce inter-session spacing.
    # Graduation must end on demonstrated success. A rating-2 Hard/confused
    # answer can leave cumulative accuracy at a tier threshold (for example
    # 3/4 correct -> Hard -> 3/5 = 60% in box 3), but it is not evidence that
    # the word is ready to leave acquisition. Historical audit found two such
    # graduations, including one in the 2026-07-15 bookifier cohort.
    if not graduated and scheduler_rating_int >= 3:
        new_times_seen = ulk.times_seen
        new_times_correct = ulk.times_correct
        accuracy = new_times_correct / new_times_seen if new_times_seen > 0 else 0

        # Tier E: Elapsed-interval graduation. A correct recognition after a long
        # real gap proves consolidation more strongly than the Leitner ramp itself,
        # so graduate from any box. Requires rating >= 3 (a *failed* review after a
        # long gap means it was forgotten — no graduation), unlike tiers 1-3 which
        # ignore the current rating. The intro working-memory gate is definitionally
        # satisfied by a multi-day gap; not_recent_intro kept for symmetry.
        if (not recent_intro and not retest_gate and scheduler_rating_int >= 3
                and elapsed_since_last is not None
                and elapsed_since_last >= ELAPSED_GRADUATION_MIN_INTERVAL):
            graduated = True
            grad_reason = "elapsed_interval"
        # Distributed-day policy: once a word has two successful acquisition
        # reviews on different UTC days, the second-day success is direct
        # consolidation evidence. Graduate immediately rather than forcing the
        # learner through an otherwise redundant third box review.
        elif (
            distributed_day_policy
            and distributed_days_confirmed
            and not recent_intro
            and not retest_gate
            and new_times_correct >= 2
            and accuracy >= 0.80
        ):
            graduated = True
            grad_reason = "distributed_confirmation"
        # Tier 1: Perfect accuracy, 3+ reviews → graduate from any box.
        # The intro-card gap blocks this too; otherwise three immediate
        # same-session correct answers could still graduate on working memory.
        elif not recent_intro and not retest_gate and accuracy >= 1.0 and new_times_seen >= 3:
            if distributed_day_policy and not distributed_days_confirmed:
                early_graduation_blocked = True
            else:
                graduated = True
                grad_reason = "perfect_accuracy"
        # Tier 2: High accuracy (≥80%), 4+ reviews → graduate from box ≥ 2
        elif not recent_intro and not retest_gate and accuracy >= 0.80 and new_times_seen >= 4 and ulk.acquisition_box >= 2:
            if distributed_day_policy and not distributed_days_confirmed:
                early_graduation_blocked = True
            else:
                graduated = True
                grad_reason = "high_accuracy"
        # Tier 3: Standard (existing criteria) — requires due for spacing
        elif is_due and (ulk.acquisition_box >= 3
              and new_times_seen >= GRADUATION_MIN_REVIEWS
              and accuracy >= GRADUATION_MIN_ACCURACY
              and _reviews_span_calendar_days(db, ulk.lemma_id, GRADUATION_MIN_CALENDAR_DAYS)):
            graduated = True
            grad_reason = "standard"

    graduation_fsrs_initialization = None
    if graduated:
        graduation_fsrs_initialization = _graduate(
            ulk, now, db=db, reason=grad_reason
        )

    # Log review
    log_entry = ReviewLog(
        lemma_id=lemma_id,
        rating=rating_int,
        reviewed_at=now,
        response_ms=response_ms,
        session_id=session_id,
        review_mode=review_mode,
        comprehension_signal=comprehension_signal,
        client_review_id=client_review_id,
        is_acquisition=True,
        was_confused=was_confused,
        fsrs_log_json={
            **(review_metadata or {}),
            "rating": rating_int,
            "state": ulk.knowledge_state,
            "acquisition_box_before": old_box,
            "acquisition_box_after": ulk.acquisition_box,
            "graduated": graduated,
            "graduation_reason": grad_reason,
            "pre_times_seen": old_times_seen,
            "pre_times_correct": old_times_correct,
            "post_times_seen": ulk.times_seen,
            "post_times_correct": ulk.times_correct,
            "pre_knowledge_state": old_knowledge_state,
            "graduation_policy_version": ACQUISITION_GRADUATION_POLICY_VERSION,
            "distributed_day_policy_version": (
                DISTRIBUTED_DAY_GRADUATION_POLICY_VERSION
                if distributed_day_policy else None
            ),
            "distributed_day_policy_enabled": distributed_day_policy,
            "distributed_days_confirmed": distributed_days_confirmed,
            "early_graduation_blocked": early_graduation_blocked,
            "graduation_fsrs_initialization": graduation_fsrs_initialization,
            "is_due_at_review": is_due,
            "elapsed_since_last_seconds": (
                elapsed_since_last.total_seconds()
                if elapsed_since_last is not None else None
            ),
            "intro_working_memory_blocked": recent_intro and scheduler_rating_int >= 3 and old_box == 1,
            "retest_credit_blocked": retest_gate,
            "acquisition_rating_applied": scheduler_rating_int,
        },
    )
    db.add(log_entry)
    if commit:
        db.commit()
    else:
        db.flush()

    next_due = ""
    if ulk.acquisition_next_due:
        next_due = ulk.acquisition_next_due.isoformat()
    elif ulk.fsrs_card_json:
        card_data = parse_json_column(ulk.fsrs_card_json)
        next_due = card_data.get("due", "")

    return {
        "lemma_id": lemma_id,
        "new_state": ulk.knowledge_state,
        "acquisition_box": ulk.acquisition_box,
        "graduated": graduated,
        "next_due": next_due,
    }


def _count_known_root_siblings(db: Session, lemma_id: int) -> int:
    """Count how many known words share the same root as the given lemma."""
    lemma = db.query(Lemma).filter(Lemma.lemma_id == lemma_id).first()
    if not lemma or not lemma.root_id:
        return 0
    return (
        db.query(UserLemmaKnowledge.lemma_id)
        .join(Lemma, Lemma.lemma_id == UserLemmaKnowledge.lemma_id)
        .filter(
            Lemma.root_id == lemma.root_id,
            Lemma.lemma_id != lemma_id,
            UserLemmaKnowledge.knowledge_state == "known",
        )
        .count()
    )


def _graduate(
    ulk: UserLemmaKnowledge,
    now: datetime,
    db: Session | None = None,
    reason: Optional[str] = None,
) -> dict:
    """Graduate a word from acquisition to FSRS."""
    from fsrs import Card, Rating

    ulk.knowledge_state = "learning"
    ulk.acquisition_box = None
    ulk.acquisition_next_due = None
    ulk.graduated_at = now

    rating = Rating.Good
    root_boost = False
    if db is not None:
        known_siblings = _count_known_root_siblings(db, ulk.lemma_id)
        if known_siblings >= ROOT_SIBLING_THRESHOLD:
            rating = Rating.Easy
            root_boost = True

    card = Card()
    # Use the same scheduler policy as every subsequent FSRS review. The old
    # local Scheduler() silently ignored the production retention target.
    fsrs_scheduler = standard_scheduler()
    new_card, _ = fsrs_scheduler.review_card(card, rating, now)
    ulk.fsrs_card_json = new_card.to_dict()

    log_interaction(
        event="word_graduated",
        lemma_id=ulk.lemma_id,
        times_seen=ulk.times_seen,
        times_correct=ulk.times_correct,
        root_boost=root_boost,
        graduation_reason=reason,
    )
    return {
        "policy_version": FSRS_GRADUATION_INITIALIZATION_POLICY_VERSION,
        "scheduler_policy_version": FSRS_SCHEDULER_POLICY_VERSION,
        "desired_retention": fsrs_scheduler.desired_retention,
        "applied_rating": int(rating),
        "root_boost": root_boost,
        "due": new_card.due.isoformat(),
    }


def get_acquisition_due(
    db: Session,
    now: Optional[datetime] = None,
) -> list[int]:
    """Get lemma_ids of words due for acquisition review."""
    if now is None:
        now = datetime.now(timezone.utc)

    rows = (
        db.query(UserLemmaKnowledge.lemma_id)
        .filter(
            maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring",
            UserLemmaKnowledge.acquisition_box.isnot(None),
            UserLemmaKnowledge.acquisition_next_due <= now,
        )
        .all()
    )
    return [r[0] for r in rows]


def get_acquisition_stats(db: Session) -> dict:
    """Get summary stats about the acquisition pipeline."""
    acquiring = (
        db.query(UserLemmaKnowledge)
        .filter(maintenance_clause(), UserLemmaKnowledge.knowledge_state == "acquiring")
        .all()
    )

    box_counts = {1: 0, 2: 0, 3: 0}
    for ulk in acquiring:
        box = ulk.acquisition_box or 1
        if box in box_counts:
            box_counts[box] += 1

    now = datetime.now(timezone.utc)
    due_count = 0
    for ulk in acquiring:
        if ulk.acquisition_next_due:
            due_dt = ulk.acquisition_next_due
            if due_dt.tzinfo is None:
                due_dt = due_dt.replace(tzinfo=timezone.utc)
            if due_dt <= now:
                due_count += 1

    return {
        "total_acquiring": len(acquiring),
        "box_1": box_counts[1],
        "box_2": box_counts[2],
        "box_3": box_counts[3],
        "due_now": due_count,
    }
