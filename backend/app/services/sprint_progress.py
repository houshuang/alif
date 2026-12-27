"""Read-only pace against a fixed starting count, independent of intake gates."""
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from datetime import datetime, timedelta, timezone
from math import ceil

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models import ReviewLog
from app.services.intake_sprint import configured
from app.services.known_words import KNOWN_WORD_STATES, count_known_words


@lru_cache(maxsize=14)
def _snapshot_known(path: Path) -> int:
    # Only completed, immutable backups. Never open the live database this way.
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        placeholders = ",".join("?" for _ in KNOWN_WORD_STATES)
        return conn.execute(
            f"SELECT count(*) FROM user_lemma_knowledge WHERE knowledge_state IN ({placeholders})",
            KNOWN_WORD_STATES,
        ).fetchone()[0]


def _net_change(directory: str | None, boundary: datetime, known: int) -> int | None:
    if not isinstance(directory, str) or not directory:
        return None
    try:
        # A later daytime backup would silently discard part of the day's gain.
        pattern = f"alif_{boundary:%Y%m%d}_0000[0-5][0-9].db"
        snapshot = min(Path(directory).glob(pattern), default=None)
        return known - _snapshot_known(snapshot) if snapshot else None
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        # Retry next refresh if the midnight backup wasn't ready or readable.
        return None


def sprint_progress(db: Session, now: datetime | None = None) -> dict | None:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    current = configured(now)
    if current is None:
        return None
    plan, cfg = current
    tracker = cfg.get("tracker")
    if not isinstance(tracker, dict):
        return None
    baseline = tracker.get("starting_known")
    daily = tracker.get("daily_goal")
    weekly = tracker.get("weekly_goal")
    if (type(baseline) is not int or not 0 <= baseline < plan.goal
            or any(type(x) is not int or x < 1 for x in (daily, weekly))):
        return None

    # Same unit as the intake ladder. One primary answer, even for a passage.
    # Include the whole calendar week when the sprint begins midweek.
    day = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    monday = day - timedelta(days=day.weekday())
    today, week = db.query(
        func.count(case((ReviewLog.reviewed_at >= day, 1))),
        func.count(ReviewLog.id),
    ).filter(
        ReviewLog.review_mode == "reading", ReviewLog.credit_type == "primary",
        ReviewLog.reviewed_at >= monday, ReviewLog.reviewed_at <= now.replace(tzinfo=None),
    ).one()
    start = datetime.fromisoformat(cfg["start"])
    end = datetime.fromisoformat(cfg["end"])
    known = count_known_words(db)
    elapsed = (now - start) / (end - start)
    # Count remaining practice dates, including today, in the deadline's zone.
    deadline = (end - timedelta(microseconds=1)).date()
    days = (deadline - now.astimezone(end.tzinfo).date()).days + 1
    return dict(
        today=today, week=week, daily_goal=daily, weekly_goal=weekly,
        net_today=_net_change(tracker.get("snapshot_dir"), day, known),
        net_week=_net_change(tracker.get("snapshot_dir"), monday, known),
        known=known, goal=plan.goal, starting_known=baseline,
        pace_known=baseline + int((plan.goal - baseline) * elapsed),
        deadline=deadline.isoformat(),
        needed_per_day=ceil(max(0, plan.goal - known) * 10 / days) / 10,
    )
