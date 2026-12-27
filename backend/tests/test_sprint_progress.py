import json
from datetime import datetime, timedelta, timezone

import pytest

from app.models import Lemma, ReviewLog, UserLemmaKnowledge
from app.services.sprint_progress import sprint_progress


@pytest.fixture
def window(tmp_path, monkeypatch):
    path = tmp_path / "plan.json"
    monkeypatch.setenv("ALIF_INTAKE_SPRINT", str(path))
    path.write_text(json.dumps({
        "start": "2026-12-26T00:00:00+01:00", "end": "2026-12-30T00:00:00+01:00",
        "goal": 10, "reading": [123], "topic": [456],
        "tracker": {"starting_known": 2, "daily_goal": 5, "weekly_goal": 31},
    }))
    return path


def test_week_and_day_are_primary_reading_only(db_session, window):
    now = datetime(2026, 12, 27, 23, tzinfo=timezone.utc)
    db_session.add(Lemma(lemma_id=1, lemma_ar="بيت", lemma_ar_bare="بيت"))
    db_session.flush()
    for when, mode, credit in [
        ("2026-12-20 23:59", "reading", "primary"),
        ("2026-12-21 00:00", "reading", "primary"),
        ("2026-12-27 00:00", "reading", "primary"),
        ("2026-12-27 12:00", "reading", "primary"),
        ("2026-12-27 12:00", "reading", "collateral"),
        ("2026-12-27 12:00", "listening", "primary"),
        ("2026-12-27 12:00", "quiz", "primary"),
        ("2026-12-27 12:00", "fragment", "primary"),
        ("2026-12-28 00:00", "reading", "primary"),
    ]:
        db_session.add(ReviewLog(lemma_id=1, rating=1, credit_type=credit, review_mode=mode,
                                 reviewed_at=datetime.fromisoformat(when)))
    db_session.add(UserLemmaKnowledge(lemma_id=1, knowledge_state="known"))
    db_session.commit()
    assert sprint_progress(db_session, now) == dict(
        today=2, week=3, known=1, goal=10, pace_known=6, starting_known=2,
        daily_goal=5, weekly_goal=31, deadline="2026-12-29", needed_per_day=4.5,
    )
    monday = sprint_progress(db_session, now + timedelta(hours=1))
    assert monday["today"] == monday["week"] == 1
    db_session.query(UserLemmaKnowledge).update({"knowledge_state": "lapsed"})
    db_session.commit()
    assert sprint_progress(db_session, now)["known"] == 0


def test_endpoint_whitelists_progress_during_pause_and_after_success(client, db_session, window):
    cfg = json.loads(window.read_text())
    now = datetime.now(timezone.utc)
    cfg.update(start=(now-timedelta(days=1)).isoformat(), end=(now+timedelta(days=1)).isoformat())
    window.write_text(json.dumps(cfg))
    data = client.get("/api/review/sprint").json()
    assert data["today"] == data["week"] == 0
    assert not {"reading", "topic", "tracker"}.intersection(data)
    for i in range(11):
        db_session.add(Lemma(lemma_id=i+1, lemma_ar=str(i), lemma_ar_bare=str(i)))
    db_session.flush()
    db_session.add_all(UserLemmaKnowledge(lemma_id=i+1, knowledge_state="known") for i in range(11))
    db_session.commit()
    data = client.get("/api/review/sprint").json()
    assert data["known"] == 11 and data["needed_per_day"] == 0
    assert sprint_progress(db_session, now+timedelta(days=1)) is None
    del cfg["tracker"]
    window.write_text(json.dumps(cfg))
    assert client.get("/api/review/sprint").json() is None
