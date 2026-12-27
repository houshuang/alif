"""Optional private intake priorities and a bounded increase in acquisition."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import ReviewLog, UserLemmaKnowledge as Knowledge


@dataclass(frozen=True)
class Sprint:
    goal: int
    topic: tuple[int, ...]
    reading: tuple[int, ...]

    @property
    def focus(self) -> set[int]:
        return set(self.topic) | set(self.reading)


def configured(now: datetime) -> tuple[Sprint, dict] | None:
    """The tracker stays visible during a safety pause and after reaching the goal."""
    path = os.getenv("ALIF_INTAKE_SPRINT")
    if not path:
        return None
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    try:
        cfg = json.loads(Path(path).read_text())
        if not datetime.fromisoformat(cfg["start"]) <= now < datetime.fromisoformat(cfg["end"]):
            return None
        plan = Sprint(cfg["goal"], tuple(cfg["topic"]), tuple(cfg["reading"]))
        if any(type(x) is not int or x <= 0 for x in (plan.goal, *plan.topic, *plan.reading)):
            raise ValueError("expected positive integers")
    except (OSError, ValueError, KeyError, TypeError):
        logging.getLogger(__name__).warning("Invalid intake sprint file, using normal policy")
        return None
    return plan, cfg


def active(db: Session, now: datetime | None = None) -> Sprint | None:
    """Evaluate once per short-lived request, never cache across sessions."""
    from app.services.frequent_intake import frequent_intake_active
    from app.services.learning_policy import novel_sprint_enabled

    now = now or datetime.now(timezone.utc)
    configured_plan = configured(now)
    if not configured_plan:
        return None
    plan, _ = configured_plan
    if not novel_sprint_enabled() or not frequent_intake_active(db):
        return None
    key = (plan, int(now.timestamp()) // 60, db.get_transaction())
    cached = db.info.get("intake_sprint_health")
    if not cached or cached[0] != key:
        cached = (key, _healthy(db, now, plan.goal))
        db.info["intake_sprint_health"] = cached
    return plan if cached[1] else None


def _healthy(db: Session, now: datetime, goal: int) -> bool:
    from app.services.acquisition_service import _main_fsrs_due_count
    from app.services.fsrs_service import card_retrievability

    ratings = [r for r, in db.query(ReviewLog.rating).filter(
        ReviewLog.review_mode == "reading", ReviewLog.credit_type == "primary",
        ReviewLog.reviewed_at >= now - timedelta(days=7), ReviewLog.reviewed_at <= now,
    )]
    if not ratings or sum(r >= 3 for r in ratings) < .75 * len(ratings):
        return False
    known = db.query(Knowledge.attention_disposition, Knowledge.fsrs_card_json).filter(
        Knowledge.knowledge_state == "known"
    ).all()
    if len(known) >= goal or _main_fsrs_due_count(db, now) >= 550:
        return False
    fragile = 0
    for disposition, card in known:
        if disposition == "maintain" and card:
            p = card_retrievability(card, now)
            if p is None or p < .8:
                fragile += 1
                if fragile >= 325:
                    return False
    return True


def prioritize(scored: list[dict], ranks: dict[int, int], plan: Sprint) -> list[dict]:
    """Mix before truncation. Keep rank dominant and diversify the first root pass."""
    by_id = {c["lemma_id"]: c for c in scored}
    common = [lid for lid in by_id if ranks.get(lid, 2001) <= 2000]
    common.sort(key=lambda lid: (
        ranks[lid] > 1000,
        ranks[lid] - 60 * min(3, by_id[lid]["score_breakdown"]["known_siblings"]),
    ))
    roots = set()
    first, later = [], []
    for lid in common:
        root = by_id[lid]["root_id"]
        (later if root and root in roots else first).append(lid)
        roots.add(root)
    freq = deque(first + later)
    topic, reading = deque(plan.topic), deque(plan.reading)
    result = []
    while freq or topic or reading:
        for queue in (freq, topic, freq, reading):
            while queue:
                item = by_id.pop(queue.popleft(), None)
                if item is not None:
                    result.append(item)
                    break
    return result + list(by_id.values())
