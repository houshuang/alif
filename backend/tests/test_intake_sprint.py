import json
from datetime import datetime, timedelta, timezone

import pytest

from app.models import BookFrequencyEntry, Lemma, ReviewLog, UserLemmaKnowledge
from app.services import acquisition_service, frequent_intake, intake_sprint
from app.services.automatic_attention import refresh_attention
from app.services.word_selector import select_next_words


@pytest.fixture
def sprint(db_session, monkeypatch, tmp_path):
    now = datetime.now(timezone.utc)
    monkeypatch.setenv("ALIF_NOVEL_SPRINT", "1")
    monkeypatch.setenv("ALIF_LOW_ENERGY_MAINTENANCE_EXPERIMENT", "1")
    monkeypatch.setenv("ALIF_FREQUENT_WORD_INTAKE", "1")
    monkeypatch.setenv("ALIF_BOOK_FREQUENCY_LANES", "1")
    path = tmp_path / "plan.json"
    monkeypatch.setenv("ALIF_INTAKE_SPRINT", str(path))
    for i, word in enumerate(("كتاب", "بيت", "جبل", "قلم", "مكتب", "صورة"), 1):
        db_session.add(Lemma(lemma_id=i, lemma_ar=word, lemma_ar_bare=word, gloss_en="item",
                             gates_completed_at=now, source="study", pos="noun"))
        db_session.flush()
        if i <= 2:
            db_session.add(BookFrequencyEntry(rank=i, lemma_id=i, lemma_key=word, count=20,
                                              version="book_frequency_v1"))
    db_session.add(ReviewLog(lemma_id=1, reviewed_at=now - timedelta(hours=1),
                             rating=3, review_mode="reading", credit_type="primary"))
    db_session.commit()
    path.write_text(json.dumps(dict(start=(now-timedelta(days=1)).isoformat(),
                                    end=(now+timedelta(days=1)).isoformat(),
                                    goal=1, topic=[3, 6], reading=[4])))
    return now


def test_rotation_before_slice_and_parked_exclusion(db_session, sprint):
    db_session.add(UserLemmaKnowledge(lemma_id=6, knowledge_state="encountered",
                                      attention_disposition="parked"))
    db_session.commit()
    refresh_attention(db_session, now=sprint)
    db_session.commit()
    assert [c["lemma_id"] for c in select_next_words(db_session, count=4)] == [1, 3, 2, 4]
    assert frequent_intake.frequent_new_room(db_session, sprint) == 16
    assert frequent_intake.admits_new_frequent_word(db_session, 3, sprint)
    assert not frequent_intake.admits_new_frequent_word(db_session, 5, sprint)
    assert db_session.query(UserLemmaKnowledge).filter_by(lemma_id=6).one().attention_disposition == "parked"


@pytest.mark.parametrize("reason", ["expiry", "accuracy", "goal", "debt", "disabled"])
def test_normal_allowance_returns(db_session, sprint, monkeypatch, reason):
    if reason == "expiry":
        sprint += timedelta(days=1)
    if reason == "accuracy":
        db_session.add(ReviewLog(lemma_id=1, reviewed_at=sprint, rating=1,
                                 review_mode="reading", credit_type="primary"))
    if reason == "goal":
        db_session.add(UserLemmaKnowledge(lemma_id=2, knowledge_state="known"))
    if reason == "debt":
        monkeypatch.setattr(acquisition_service, "_main_fsrs_due_count", lambda *_: 550)
    if reason == "disabled":
        monkeypatch.delenv("ALIF_INTAKE_SPRINT")
    db_session.commit()
    assert not intake_sprint.active(db_session, sprint)
    assert frequent_intake.frequent_new_room(db_session, sprint) == 12
    assert not frequent_intake.admits_new_frequent_word(db_session, 3, sprint)


def test_common_root_bonus_and_deduplication():
    candidates = [dict(lemma_id=i, root_id=root, score_breakdown={"known_siblings": n})
                  for i, root, n in [(1, 1, 0), (2, 2, 2), (3, 2, 2), (4, 3, 0)]]
    result = intake_sprint.prioritize(candidates, {1: 1200, 2: 1250, 3: 1260},
                                     intake_sprint.Sprint(10, (2, 4), (4,)))
    assert [c["lemma_id"] for c in result] == [2, 4, 1, 3]


def test_real_intake_starts_mixed_batch_without_awarding_credit(db_session, sprint):
    from app.services.sentence_selector import introduce_frequent_words

    refresh_attention(db_session, now=sprint)
    db_session.commit()
    assert introduce_frequent_words(db_session, sprint) == [1, 3, 2, 4]
    db_session.flush()
    rows = db_session.query(UserLemmaKnowledge).filter_by(knowledge_state="acquiring").all()
    assert len(rows) == 4
    assert all(k.acquisition_box == 1 and not k.times_seen for k in rows)
    assert frequent_intake.frequent_new_room(db_session, sprint) == 12


@pytest.mark.parametrize("cards, expected", [(1, 2), (20, 6), (60, 10)])
def test_recovery_ladder(db_session, sprint, monkeypatch, cards, expected):
    monkeypatch.setattr(acquisition_service, "_recovery_backlog_counts", lambda *_: (60, 50))
    monkeypatch.setattr(acquisition_service, "RECOVERY_MIN_SENTENCES_FOR_ANY_INTRO", 20)
    monkeypatch.setattr(acquisition_service, "RECOVERY_MIN_SENTENCES_FOR_FULL_BUDGET", 60)
    db_session.add_all(ReviewLog(lemma_id=1, rating=3, reviewed_at=sprint, review_mode="reading",
                                 credit_type="primary") for _ in range(cards))
    db_session.commit()
    assert acquisition_service.recovery_status(db_session, sprint)["intro_budget_today"] == expected


def test_goal_rechecked_after_commit(db_session, sprint):
    assert intake_sprint.active(db_session, sprint)
    db_session.add(UserLemmaKnowledge(lemma_id=1, knowledge_state="known"))
    db_session.commit()
    assert not intake_sprint.active(db_session, sprint)


def test_fragile_maintenance_limit(db_session, sprint):
    from fsrs import Card

    card = Card(stability=1, last_review=sprint-timedelta(days=90)).to_dict()
    for lid in range(7, 332):
        db_session.add(Lemma(lemma_id=lid, lemma_ar=str(lid), lemma_ar_bare=str(lid)))
    db_session.flush()
    db_session.add_all(UserLemmaKnowledge(lemma_id=lid, knowledge_state="known",
                                          fsrs_card_json=card) for lid in range(7, 332))
    db_session.commit()
    assert not intake_sprint._healthy(db_session, sprint, 1000)
    db_session.query(UserLemmaKnowledge).filter_by(lemma_id=7).update(
        {"attention_disposition": "reading_support"})
    db_session.flush()
    assert intake_sprint._healthy(db_session, sprint, 1000)
