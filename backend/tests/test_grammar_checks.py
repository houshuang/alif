from datetime import datetime, timedelta

import pytest

from app.models import GrammarCheckAnswer, GrammarCheckItem, ReviewLog, UserLemmaKnowledge
from app.services import grammar_checks as checks


def _raw(key, category, arabic, **kw):
    return {"key": key, "category": category, "arabic": arabic,
            "options": ["right", "wrong a", "wrong b", "wrong c"], "note": "n", **kw}


def _seed(db):
    checks.import_items(db, [
        _raw("n1", "number", "أ"), _raw("n2", "number", "ب"),
        _raw("p1", "person", "ج"), _raw("t1", "tense", "د", kind="word", display="دَ"),
    ], batch="test")
    return {i.arabic_text: i.id for i in db.query(GrammarCheckItem)}


def test_import_rejects_duplicate_options_and_unknown_category(db_session):
    with pytest.raises(ValueError):
        checks.import_items(db_session, [{**_raw("x", "number", "أ"), "options": ["a", "A", "b", "c"]}])
    with pytest.raises(ValueError):
        checks.import_items(db_session, [_raw("x", "mood", "أ")])


def test_reimport_updates_instead_of_duplicating(db_session):
    _seed(db_session)
    out = checks.import_items(db_session, [{**_raw("n1", "number", "أ"), "note": "changed"}])
    assert out == {"created": 0, "updated": 1}
    assert db_session.query(GrammarCheckItem).filter_by(arabic_text="أ").one().note == "changed"


def test_selection_alternates_categories_and_puts_wrong_before_right(db_session):
    ids = _seed(db_session)
    first = [i["item_id"] for i in checks.select_items(db_session, limit=3)]
    assert {ids["أ"], ids["ج"], ids["د"]} == set(first)   # one per category before a second "number"

    checks.record_answer(db_session, ids["أ"], 0)   # right
    checks.record_answer(db_session, ids["ج"], 2)   # wrong
    order = [i["item_id"] for i in checks.select_items(db_session, limit=4)]
    assert order.index(ids["ب"]) < order.index(ids["ج"]) < order.index(ids["أ"])
    assert [i["item_id"] for i in checks.select_items(db_session, category="person")] == [ids["ج"]]
    assert ids["ب"] not in [i["item_id"] for i in checks.select_items(db_session, exclude={ids["ب"]})]


def test_grouped_selection_finishes_one_category_before_the_next(db_session):
    ids = _seed(db_session)
    order = [i["item_id"] for i in checks.select_items(db_session, limit=4, grouped=True)]
    assert order == [ids["أ"], ids["ب"], ids["ج"], ids["د"]]   # number, number, person, tense

    for key in ("أ", "ب"):
        checks.record_answer(db_session, ids[key], 0)
    order = [i["item_id"] for i in checks.select_items(db_session, limit=4, grouped=True)]
    assert order[-2:] == [ids["أ"], ids["ب"]]   # a finished category goes last
    assert set(client_guides := checks.summary(db_session)["guides"]) == set(checks.CATEGORIES) and all(client_guides.values())


def test_answer_is_recorded_once_and_leaves_scheduling_alone(client, db_session):
    ids = _seed(db_session)
    body = {"item_id": ids["أ"], "chosen_index": 1, "response_ms": 900, "client_answer_id": "a-1"}
    first = client.post("/api/grammar-checks/answer", json=body).json()
    again = client.post("/api/grammar-checks/answer", json=body).json()
    assert first == {"is_correct": False, "answer_index": 0, "duplicate": False}
    assert again["duplicate"] is True
    assert db_session.query(GrammarCheckAnswer).count() == 1
    assert db_session.query(ReviewLog).count() == 0
    assert db_session.query(UserLemmaKnowledge).count() == 0

    summary = client.get("/api/grammar-checks/summary").json()
    assert summary["categories"]["number"] == {"items": 2, "answered": 1, "first_correct": 0, "wrong_now": 1}
    assert client.post("/api/grammar-checks/answer", json={"item_id": 9999, "chosen_index": 0}).status_code == 404


def test_undo_removes_the_answer_and_export_lists_the_rest(client, db_session):
    ids = _seed(db_session)
    client.post("/api/grammar-checks/answer", json={"item_id": ids["أ"], "chosen_index": 2, "client_answer_id": "slip"})
    client.post("/api/grammar-checks/answer", json={"item_id": ids["ج"], "chosen_index": 0, "client_answer_id": "kept"})
    assert client.post("/api/grammar-checks/answer/undo", json={"client_answer_id": "slip"}).json() == {"removed": True}
    assert client.post("/api/grammar-checks/answer/undo", json={"client_answer_id": "slip"}).json() == {"removed": False}

    answers = client.get("/api/grammar-checks/export").json()["answers"]
    assert [(a["arabic"], a["chosen"], a["is_correct"]) for a in answers] == [("ج", "right", True)]
    assert client.get("/api/grammar-checks/summary").json()["categories"]["number"]["answered"] == 0
    assert ids["أ"] in [i["item_id"] for i in checks.select_items(db_session, limit=3)]   # unanswered again


def test_next_and_page_endpoints(client, db_session):
    _seed(db_session)
    items = client.get("/api/grammar-checks/next?limit=2").json()["items"]
    assert len(items) == 2 and len(items[0]["options"]) == 4
    assert client.get("/api/grammar-checks/next?category=mood").status_code == 422
    page = client.get("/api/grammar-checks/page")
    assert page.status_code == 200 and "Grammar checks" in page.text


def test_contrasts_travel_with_the_item_and_must_line_up_with_the_options(db_session):
    contrasts = [None, "ب", "ج", "د"]
    checks.import_items(db_session, [{**_raw("n1", "number", "أ"), "contrasts": contrasts}])
    assert checks.select_items(db_session, limit=1)[0]["contrasts"] == contrasts
    with pytest.raises(ValueError):
        checks.import_items(db_session, [{**_raw("n2", "number", "ب"), "contrasts": ["أ", "ب", "ج", "د"]}])


def test_due_only_rests_an_item_after_a_right_answer_and_longer_after_two(db_session):
    ids = _seed(db_session)
    once, twice, wrong = ids["أ"], ids["ب"], ids["ج"]
    checks.record_answer(db_session, once, 0)
    checks.record_answer(db_session, twice, 0)
    checks.record_answer(db_session, twice, 0)
    checks.record_answer(db_session, wrong, 0)
    checks.record_answer(db_session, wrong, 1)
    now = datetime.utcnow()

    def due(at):
        return {i["item_id"] for i in checks.select_items(db_session, limit=10, due_only=True, now=at)}

    assert due(now) == {wrong, ids["د"]}                      # never answered, or last answered wrong
    assert due(now + timedelta(hours=checks.RIGHT_ONCE_REST_HOURS + 1)) == {wrong, ids["د"], once}
    assert twice in due(now + timedelta(days=checks.RIGHT_TWICE_REST_DAYS + 1))
