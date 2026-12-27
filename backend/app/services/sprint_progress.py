"""Read-only pace against a fixed starting count, independent of intake gates."""
from datetime import datetime, timedelta, timezone
from math import ceil

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.models import ReviewLog
from app.services.intake_sprint import configured
from app.services.known_words import count_known_words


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
        known=known, goal=plan.goal, starting_known=baseline,
        pace_known=baseline + int((plan.goal - baseline) * elapsed),
        deadline=deadline.isoformat(),
        needed_per_day=ceil(max(0, plan.goal - known) * 10 / days) / 10,
    )
