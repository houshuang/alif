"""Credit, undo, recount and reading findings for the form-recovery ledger."""
from datetime import datetime, timedelta, timezone

from app.models import (
    Lemma, LookupMiss, ReviewLog, Root, SentenceWord, UserLemmaKnowledge, WordReviewEvidence,
)
from app.services.confusion_service import classify_surface_morphology
from app.services.form_patterns import form_pattern
from app.services.form_recovery_service import (
    open_form_episode_from_reading, open_form_recovery_episodes, recount_form_recovery,
)
from app.services.fsrs_service import create_new_card
from app.services.sentence_review_service import submit_sentence_review, undo_sentence_review
from scripts.log_page_findings import store_findings
from tests.test_sentence_review import _evidence, _seed_sentence, _seed_word


def _strong(db, lemma_id: int) -> UserLemmaKnowledge:
    now = datetime.now(timezone.utc)
    row = db.query(UserLemmaKnowledge).filter_by(lemma_id=lemma_id).one()
    row.knowledge_state = "known"
    row.fsrs_card_json = {
        **create_new_card(), "state": 2, "step": None, "stability": 300.0, "difficulty": 3.0,
        "last_review": (now - timedelta(days=1)).isoformat(),
        "due": (now + timedelta(days=90)).isoformat(),
    }
    return row


def _watch(db) -> tuple[Lemma, UserLemmaKnowledge]:
    """A strong verb (not due) that is collateral in sentences targeting a noun."""
    _seed_word(db, 1, "كتاب", "book")
    verb = _seed_word(db, 2, "شاهد", "to watch")
    verb.pos = "verb"
    knowledge = _strong(db, 2)
    open_form_episode_from_reading(
        knowledge, verb, surface="أُشَاهِدْ", sentence_ar="لَمْ أُشَاهِدْ مِنْهُ إِلَّا الْقَلِيلَ",
        source="page", now=datetime.now(timezone.utc) - timedelta(days=3),
    )
    return verb, knowledge


def _read(db, sentence_id: int, surface: str, review_id: str) -> dict:
    _seed_sentence(db, sentence_id, "x", "x", target_lemma_id=1, word_ids=[1, 2])
    words = db.query(SentenceWord).filter_by(sentence_id=sentence_id).order_by(SentenceWord.position).all()
    words[0].surface_form, words[1].surface_form = "كِتَاب", surface
    db.commit()
    return submit_sentence_review(
        db, sentence_id=sentence_id, primary_lemma_id=1, comprehension_signal="understood",
        client_review_id=review_id, word_evidence_protocol_version=3,
        word_review_evidence=[_evidence(w) for w in words],
    )


def test_exposure_only_readings_close_a_form_without_review_rows(db_session):
    _, knowledge = _watch(db_session)
    card = dict(knowledge.fsrs_card_json)

    for n in (1, 2):
        out = _read(db_session, n, "أُشَاهِدُ", f"r{n}")
        assert {r["lemma_id"]: r["credit_type"] for r in out["word_results"]}[2] == "exposure"

    db_session.refresh(knowledge)
    assert open_form_recovery_episodes(knowledge) == []
    assert db_session.query(ReviewLog).filter_by(lemma_id=2).count() == 0
    assert knowledge.fsrs_card_json == card


def test_undo_reopens_a_form_closed_by_an_exposure_only_reading(db_session):
    _, knowledge = _watch(db_session)
    _read(db_session, 1, "أُشَاهِدُ", "r1")
    _read(db_session, 2, "وَأُشَاهِدُ", "r2")
    db_session.refresh(knowledge)
    assert open_form_recovery_episodes(knowledge) == []

    undo_sentence_review(db_session, "r2")

    db_session.refresh(knowledge)
    episode = open_form_recovery_episodes(knowledge)[0]
    assert [s["sentence_id"] for s in episode["successes"]] == [1]


def test_another_person_of_the_verb_does_not_count(db_session):
    _, knowledge = _watch(db_session)
    _read(db_session, 1, "يُشَاهِدُ", "r1")
    _read(db_session, 2, "شَاهَدْتُ", "r2")
    db_session.refresh(knowledge)
    assert open_form_recovery_episodes(knowledge)[0]["successes"] == []


def test_recount_applies_stored_green_evidence_once(db_session):
    verb, knowledge = _watch(db_session)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = [
        WordReviewEvidence(
            client_review_id=f"old{n}", review_log_id=None, sentence_word_id=n, sentence_id=n,
            surface_form=surface, rating=rating, front_initial_tashkeel_visible=True,
            created_at=now + offset,
        )
        for n, (surface, rating, offset) in enumerate([
            ("أُشَاهِدُ", 3, -timedelta(days=9)),  # before the miss
            ("أُشَاهِدُ", 2, -timedelta(days=2)),  # not a correct reading
            ("أُشَاهِدُ", 3, -timedelta(days=2)),
        ], start=1)
    ]

    assert recount_form_recovery(knowledge, verb, rows) == 1
    assert recount_form_recovery(knowledge, verb, rows) == 0
    assert len(open_form_recovery_episodes(knowledge)[0]["successes"]) == 1


def test_first_person_present_is_classified_as_present():
    verb = Lemma(lemma_ar="شَاهَدَ", lemma_ar_bare="شاهد", gloss_en="to watch", pos="verb")
    assert classify_surface_morphology("أُشَاهِدُ", verb)["category"] == "verb_present"
    assert classify_surface_morphology("شَاهَدْتُ", verb)["category"] == "verb_other"


def test_form_patterns():
    def verb(ar: str, root: str) -> Lemma:
        return Lemma(lemma_ar=ar, lemma_ar_bare=ar, pos="verb", root=Root(root=root))

    cases = [
        ("تَنْسَ", verb("نسي", "ن.س.ي"), "shortened_weak_verb"),
        ("يَأْتِ", verb("أتى", "أ.ت.ي"), "shortened_weak_verb"),
        ("يَحُلْ", verb("حال", "ح.و.ل"), "shortened_weak_verb"),
        ("يُصِبِ", verb("أصاب", "ص.و.ب"), "shortened_weak_verb"),
        ("أَنْسَى", verb("نسي", "ن.س.ي"), "present_i_we"),
        ("وَأُشَاهِدُ", verb("شاهد", "ش.ه.د"), "present_i_we"),
        ("تُعْطِينِي", verb("أعطى", "ع.ط.و"), "verb_with_pronoun"),
        ("أَعْطَى", verb("أعطى", "ع.ط.و"), "past_or_command"),
        ("تَصُونُ", verb("صان", "ص.و.ن"), "present_you_she"),
    ]
    assert [(s, form_pattern(s, lemma)) for s, lemma, _ in cases] == [(s, p) for s, _, p in cases]


def test_page_findings_open_forms_but_never_whole_word_misses(db_session):
    verb = _seed_word(db_session, 2, "نسي", "to forget")
    verb.pos = "verb"
    _seed_word(db_session, 3, "تينة", "fig")
    db_session.commit()
    findings = [
        {"mark": "F", "lemma_id": 2, "lemma_ar": "نسي", "surface": "تَنْسَ", "sentence": "وَلَا تَنْسَ"},
        {"mark": "S", "lemma_id": 3, "lemma_ar": "تينة", "surface": "تِينٍ", "sentence": "شَجَرَةُ تِينٍ"},
        {"mark": "M", "surface": "وَفَهِمْتُ", "sentence": "وَفَهِمْتُ قَبْلَ أَنْ أَقْرَأَهَا"},
    ]
    for _ in range(2):
        store_findings(db_session, findings, datetime(2026, 12, 18, 10, tzinfo=timezone.utc))

    knowledge = db_session.query(UserLemmaKnowledge).filter_by(lemma_id=2).one()
    assert [e["surface_form"] for e in open_form_recovery_episodes(knowledge)] == ["تَنْسَ"]
    rows = db_session.query(LookupMiss).order_by(LookupMiss.lemma_id).all()
    assert [(r.lemma_id, r.causes_json, r.opens_miss) for r in rows] == [
        (2, ["unfamiliar_form"], False), (3, ["retrieval_lapse"], False),
    ]
    assert db_session.query(ReviewLog).count() == 0
