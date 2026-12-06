import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

from app.models import Lemma, ListeningItem, ListeningReview, ListeningState, UserLemmaKnowledge
from app.services import listening_ladder as ladder

NOW = datetime(2026, 12, 5, 12, 0, 0)


def _lemma(db, lemma_id, ar, bare):
    db.add(Lemma(lemma_id=lemma_id, lemma_ar=ar, lemma_ar_bare=bare, gloss_en="g", pos="noun"))


def _known(db, lemma_id, stability):
    db.add(UserLemmaKnowledge(lemma_id=lemma_id, knowledge_state="known",
                              fsrs_card_json=json.dumps({"stability": stability})))


def _item(db, text, words, **kw):
    item = ListeningItem(arabic_text=text, english_text="en", words_json=words,
                         features_json=ladder.static_features(words, text), **kw)
    db.add(item)
    db.flush()
    return item


def _w(surface, lemma_id=None, bare=None, status="firm"):
    return {"surface": surface, "lemma_id": lemma_id, "lemma_bare": bare, "status": status}


def test_static_features_count_connected_speech_and_forms():
    words = [
        _w("كَتَبَ", 1, "كتب"),
        _w("الْوَلَدُ", 2, "ولد"),
        _w("الدَّرْسَ", 3, "درس"),
        _w("فِي", None, None, "function"),
        _w("بَيْتِهِ", 4, "بيت"),
    ]
    f = ladder.static_features(words, "كَتَبَ الْوَلَدُ الدَّرْسَ فِي بَيْتِهِ.")
    assert f["n_words"] == 5 and f["n_content"] == 4
    assert f["n_wasl"] == 2          # after كَتَبَ and after الْوَلَدُ: the alif of al- drops
    assert f["n_sun"] == 1           # الدَّرْس: l assimilates to d
    assert f["n_clitics"] == 1       # -hi on بيت
    assert f["n_form_changes"] == 0
    assert f["n_syllables"] == len([c for c in "كَتَبَ الْوَلَدُ الدَّرْسَ فِي بَيْتِهِ" if "ً" <= c <= "ِ"])


def test_wasl_not_counted_after_a_pause_or_a_sukun():
    words = [_w("قَالَ", 1, "قال"), _w("نَعَمْ،", None, None, "function"), _w("الرَّجُلُ", 2, "رجل")]
    assert ladder.static_features(words, "قَالَ نَعَمْ، الرَّجُلُ")["n_wasl"] == 0


def test_conjugated_and_plural_forms_count_as_form_changes():
    words = [_w("كَتَبُوا", 1, "كتب"), _w("الْكُتُبَ", 2, "كتاب")]
    assert ladder.static_features(words, "كَتَبُوا الْكُتُبَ")["n_form_changes"] == 2


def test_word_initial_letters_are_not_mistaken_for_prefixes():
    words = [_w("بُيُوتٌ", 1, "بيت"), _w("وَيَكْتُبُ", 2, "كتب"), _w("لِلْبَيْتِ", 3, "بيت")]
    f = ladder.static_features(words, "بُيُوتٌ وَيَكْتُبُ لِلْبَيْتِ")
    assert f["n_clitics"] == 2       # wa- on yaktubu, li- on lil-bayt; none on buyut
    assert f["n_form_changes"] == 2  # buyut (plural), yaktubu (present)


def test_accusative_tanwin_alif_is_not_a_form_change():
    words = [_w("كِتَاباً", 1, "كتاب"), _w("جَدِيداً", 2, "جديد")]
    assert ladder.static_features(words, "كِتَاباً جَدِيداً")["n_form_changes"] == 0


def test_spoken_style_drops_case_endings_on_content_words_only():
    words = [_w("قَرَأَ", 1, "قرأ"), _w("الطَّالِبُ", 2, "طالب"), _w("فِي", None, None, "function"),
             _w("كِتَابِهِ", 3, "كتاب"), _w("أَيْضًا", 4, "أيضا"), _w("حَقٌّ.", 5, "حق")]
    item = ListeningItem(id=7, arabic_text="قَرَأَ الطَّالِبُ فِي كِتَابِهِ أَيْضًا حَقٌّ.", english_text="", words_json=words, features_json={})
    # Before al- and on al- words the ending stays; -an stays; the last word is pausal.
    assert ladder.speech_text(item, "spoken") == "قَرَأَ الطَّالِبُ فِي كِتَابِهْ أَيْضاً حَقّْ."
    assert ladder.speech_text(item, "full") == "قَرَأَ الطَّالِبُ فِي كِتَابِهِ أَيْضاً حَقّْ."


def test_spoken_style_keeps_verb_person_and_gender_endings():
    words = [_w("ذَهَبْتُ", 1, "ذهب"), _w("إِلَى", None, None, "function"), _w("بَيْتِ", 2, "بيت"),
             _w("زَمِيلَتِكِ", 3, "زميلة"), _w("أَحَبَّ", 4, "أحب"), _w("صَدِيقًا", 5, "صديق")]
    item = ListeningItem(id=8, arabic_text="ذَهَبْتُ إِلَى بَيْتِ زَمِيلَتِكِ أَحَبَّ صَدِيقًا", english_text="", words_json=words, features_json={})
    assert ladder.speech_text(item, "spoken") == "ذَهَبْتُ إِلَى بَيْتْ زَمِيلَتِكِ أَحَبَّ صَدِيقاً"


def test_spoken_style_ta_marbuta_and_reviewed_edge_cases():
    words = [_w("هَذِهِ", None, None, "function"), _w("سَيَّارَةُ", 1, "سيارة"), _w("أَخِي", 2, "أخ"),
             _w("نَسِيتُ", 3, "نسي"), _w("هَدِيَّةً", 4, "هدية"), _w("مُتَأَكِّدَاتٌ", 5, "متأكد"),
             _w("مَقْهًى", 6, "مقهى"), _w("وَالِدٌ", 7, "والد"), _w("كَتَبْنَ", 8, "كتب"), _w("كَبِيرٌ", 9, "كبير")]
    text = "هَذِهِ سَيَّارَةُ أَخِي نَسِيتُ هَدِيَّةً مُتَأَكِّدَاتٌ مَقْهًى وَالِدٌ كَتَبْنَ كَبِيرٌ"
    item = ListeningItem(id=9, arabic_text=text, english_text="", words_json=words, features_json={})
    # X-of-Y ة stays -at (ةْ), indefinite ة is -a(h), -tu "I" keeps its vowel, -āt plurals drop,
    # tanwīn on ى becomes -ā, وَالِد is not وَ + al-, the feminine plural -na stays.
    assert ladder.speech_text(item, "spoken") == \
        "هَذِهِ سَيَّارَةْ أَخِي نَسِيتُ هَدِيَّهْ مُتَأَكِّدَاتْ مَقْهَى وَالِدْ كَتَبْنَ كَبِيرْ"


def test_difficulty_rises_with_length_weak_words_and_rate_and_falls_with_repetition():
    base = {"n_syllables": 10, "n_weak": 0, "n_new": 0, "times_heard": 0, "rate": -30}
    d = ladder.difficulty(base)
    assert ladder.difficulty({**base, "n_syllables": 20}) > d
    assert ladder.difficulty({**base, "n_weak": 1}) > d
    assert ladder.difficulty({**base, "rate": 0}) > d
    assert ladder.difficulty({**base, "times_heard": 3}) < d


def test_first_cards_are_the_easiest_and_slowest(db_session):
    for lid, ar in [(1, "كتب"), (2, "ولد"), (3, "درس"), (4, "بيت"), (5, "كبير")]:
        _lemma(db_session, lid, ar, ar)
        _known(db_session, lid, 120)
    short = _item(db_session, "كَتَبَ الْوَلَدُ.", [_w("كَتَبَ", 1, "كتب"), _w("الْوَلَدُ", 2, "ولد")])
    long_ = _item(db_session, "كَتَبَ الْوَلَدُ الدَّرْسَ فِي الْبَيْتِ الْكَبِيرِ.", [
        _w("كَتَبَ", 1, "كتب"), _w("الْوَلَدُ", 2, "ولد"), _w("الدَّرْسَ", 3, "درس"),
        _w("فِي", None, None, "function"), _w("الْبَيْتِ", 4, "بيت"), _w("الْكَبِيرِ", 5, "كبير")])
    db_session.commit()
    out = ladder.select_cards(db_session, limit=1, now=NOW)
    assert out["cards"][0]["item_id"] == short.id
    assert out["cards"][0]["rate"] == ladder.RATES[0]
    assert long_.id not in [c["item_id"] for c in out["cards"]]


def test_weak_words_make_an_item_harder(db_session):
    for lid, stab in [(1, 120), (2, 10)]:
        _lemma(db_session, lid, f"w{lid}", f"w{lid}")
        _known(db_session, lid, stab)
    item = _item(db_session, "x", [_w("w1", 1, "w1"), _w("w2", 2, "w2")])
    stab = ladder.stability_map(db_session, {1, 2})
    f = ladder.live_features(item, stab, -30)
    assert f["n_weak"] == 1 and f["n_new"] == 1


def test_recently_heard_items_are_skipped_while_others_exist(db_session):
    a = _item(db_session, "أ", [_w("أ")], last_heard_at=NOW - timedelta(hours=3))
    b = _item(db_session, "ب ب ب ب ب ب", [_w("ب")] * 6)
    db_session.commit()
    ids = [c["item_id"] for c in ladder.select_cards(db_session, limit=1, now=NOW)["cards"]]
    assert ids == [b.id] and a.id not in ids


def test_review_moves_level_toward_the_outcome_and_is_idempotent(db_session):
    item = _item(db_session, "كَتَبَ", [_w("كَتَبَ")])
    db_session.commit()
    up = ladder.record_review(db_session, item_id=item.id, outcome="ear", rate=-30, client_review_id="r1", now=NOW)
    assert up["theta"] > ladder.INITIAL_THETA
    again = ladder.record_review(db_session, item_id=item.id, outcome="ear", rate=-30, client_review_id="r1", now=NOW)
    assert again["duplicate"] and db_session.query(ListeningReview).count() == 1
    down = ladder.record_review(db_session, item_id=item.id, outcome="none", rate=-30, client_review_id="r2", now=NOW)
    assert down["theta"] < up["theta"]
    review = db_session.query(ListeningReview).filter_by(client_review_id="r2").one()
    assert review.features_json["times_heard"] == 1 and 0 < review.predicted_p < 1
    assert db_session.get(ListeningItem, item.id).times_heard == 2


def test_odd_sound_flag_is_stored_with_the_review(db_session):
    a = _item(db_session, "كَتَبَ", [_w("كَتَبَ")])
    db_session.commit()
    ladder.record_review(db_session, item_id=a.id, outcome="partial", rate=-30, client_review_id="p", now=NOW)
    ladder.record_review(db_session, item_id=a.id, outcome="partial", rate=-30, client_review_id="f", odd_sound=True, now=NOW)
    rows = {r.client_review_id: r for r in db_session.query(ListeningReview)}
    assert rows["f"].odd_sound and not rows["p"].odd_sound


def test_too_hard_retires_the_sentence_and_leaves_the_level(db_session):
    item = _item(db_session, "كَتَبَ", [_w("كَتَبَ")])
    other = _item(db_session, "قَالَ", [_w("قَالَ")])
    db_session.commit()
    out = ladder.record_review(db_session, item_id=item.id, outcome="too_hard", rate=-30, now=NOW)
    assert out["theta"] == ladder.INITIAL_THETA
    assert db_session.get(ListeningItem, item.id).retired_at == NOW
    assert db_session.query(ListeningReview).one().outcome == "too_hard"
    ids = [c["item_id"] for c in ladder.select_cards(db_session, limit=5, now=NOW)["cards"]]
    assert ids == [other.id]


def test_review_never_touches_word_knowledge(db_session):
    _lemma(db_session, 1, "كتب", "كتب")
    _known(db_session, 1, 120)
    item = _item(db_session, "كَتَبَ", [_w("كَتَبَ", 1, "كتب")])
    db_session.commit()
    before = db_session.get(UserLemmaKnowledge, 1).fsrs_card_json
    ladder.record_review(db_session, item_id=item.id, outcome="none", rate=-30, missed_lemma_ids=[1], now=NOW)
    db_session.expire_all()
    ulk = db_session.get(UserLemmaKnowledge, 1)
    assert ulk.fsrs_card_json == before and not ulk.times_seen


def test_api_flow(client, db_session, tmp_path, monkeypatch):
    import app.services.tts as tts
    item = _item(db_session, "كَتَبَ الْوَلَدُ.", [_w("كَتَبَ"), _w("الْوَلَدُ")])
    db_session.commit()
    nxt = client.get("/api/listening-ladder/next?limit=3").json()
    card = nxt["cards"][0]
    assert card["item_id"] == item.id and card["audio_url"].endswith(f"rate={card['rate']}&style={card['style']}")
    monkeypatch.setattr(tts, "AUDIO_DIR", tmp_path)
    with patch("app.services.tts._edge_synthesize", AsyncMock(return_value=b"mp3")) as edge:
        assert client.get(card["audio_url"]).content == b"mp3"
        assert edge.await_args.kwargs["rate"] == "-30%"
        assert edge.await_args.args[0] == ladder.speech_text(item, card["style"])
    assert client.get(f"/api/listening-ladder/audio/{item.id}?rate=7").status_code == 400
    assert client.get(f"/api/listening-ladder/audio/{item.id}?style=sung").status_code == 400
    r = client.post("/api/listening-ladder/review", json={
        "item_id": item.id, "outcome": "ear", "rate": card["rate"], "client_review_id": "c1", "style": card["style"]})
    assert r.status_code == 200
    assert client.post("/api/listening-ladder/review", json={
        "item_id": item.id, "outcome": "bogus", "rate": -30}).status_code == 422
    stats = client.get("/api/listening-ladder/stats").json()
    assert stats["reviews"] == 1 and stats["by_ear_recent"] == 1.0


def test_generator_pairs_tokens_and_rejects_words_outside_the_vocabulary():
    from scripts.generate_listening_sentences import acceptable, build_words, length_plan
    import random

    checked = [{"surface": "قَالَ", "lemma_id": 1, "status": "firm"},
               {"surface": "نَعَمْ", "lemma_id": None, "status": "function"}]
    words = build_words("قَالَ نَعَمْ.", checked, {1: "قال"})
    assert words[1]["surface"] == "نَعَمْ." and words[0]["lemma_bare"] == "قال"
    assert acceptable(checked)
    assert not acceptable(checked + [{"surface": "x", "lemma_id": 9, "status": "outside"}])
    assert not acceptable([{"surface": "x", "lemma_id": None, "status": "unmapped"}])
    plan = length_plan(50, {3: 1.0, 9: 0.0001}, random.Random(1))
    assert len(plan) == 50 and plan.count(3) > 45


def test_each_group_mixes_an_easier_check_and_a_harder_stretch(db_session):
    items = [_item(db_session, " ".join(["كَلِمَةٌ"] * n) + f" {n}", [_w("كَلِمَةٌ")] * n) for n in range(2, 16)]
    db_session.add(ListeningState(id=1, theta=4.0, reviews=40))
    db_session.commit()
    cards = ladder.select_cards(db_session, limit=5, now=NOW)["cards"]
    assert [c["slot_target"] for c in cards] == list(ladder.SLOT_TARGETS)
    at_target = [c["predicted_p"] for c in cards if c["slot_target"] == 0.8]
    easy = next(c["predicted_p"] for c in cards if c["slot_target"] == 0.92)
    hard = next(c["predicted_p"] for c in cards if c["slot_target"] == 0.6)
    assert easy > max(at_target) and hard < min(at_target)
    assert len({c["item_id"] for c in cards}) == 5 and len(items) == 14


def test_generator_runs_only_after_recent_use(db_session):
    from scripts.generate_listening_sentences import used_recently

    item = _item(db_session, "كَتَبَ", [_w("كَتَبَ")])
    db_session.commit()
    assert not used_recently(db_session, 3, now=NOW)
    ladder.record_review(db_session, item_id=item.id, outcome="ear", rate=-30, now=NOW - timedelta(days=2))
    assert used_recently(db_session, 3, now=NOW)
    assert not used_recently(db_session, 1, now=NOW)


def test_select_cards_caps_served_sentence_length_at_six_words(db_session, monkeypatch):
    for n in (3, 4, 5, 6, 8, 10, 12):
        _item(db_session, " ".join(["كَلِمَةٌ"] * n) + f" {n}", [_w("كَلِمَةٌ")] * n)
    # Add two more 5-word items so 5+ short items exist
    _item(db_session, "كَتَبَ الْوَلَدُ الدَّرْسَ فِي الْبَيْتِ", [_w("كَلِمَةٌ")] * 5)
    _item(db_session, "قَرَأَ الطَّالِبُ الْكِتَابَ فِي الصَّبَاحِ", [_w("كَلِمَةٌ")] * 5)
    db_session.add(ListeningState(id=1, theta=4.5, reviews=60))
    db_session.commit()

    cards = ladder.select_cards(db_session, limit=5, now=NOW)["cards"]
    assert len(cards) == 5
    assert all(len(c["words"]) <= ladder.MAX_SERVED_WORDS for c in cards)

    monkeypatch.setenv(ladder.MAX_SERVED_WORDS_ENV, "0")
    uncapped = ladder.select_cards(db_session, limit=5, now=NOW)["cards"]
    assert any(len(c["words"]) > ladder.MAX_SERVED_WORDS for c in uncapped)


def test_lengths_near_level_stays_within_max_words(db_session):
    import random
    from scripts.generate_listening_sentences import MAX_WORDS, lengths_near_level

    for n in (4, 5, 6):
        _item(db_session, " ".join(["كَلِمَةٌ"] * n) + f" {n}", [_w("كَلِمَةٌ")] * n)
    db_session.add(ListeningState(id=1, theta=4.5, reviews=50))
    db_session.commit()

    plan = lengths_near_level(db_session, 60, random.Random(42))
    assert len(plan) == 60
    assert max(plan) <= MAX_WORDS
    assert min(plan) >= 2


def test_ensure_leading_silence_falls_back_on_invalid_bytes_and_pads_real_audio(tmp_path):
    import shutil
    import subprocess
    from app.services.tts import ensure_leading_silence

    fake = tmp_path / "fake.mp3"
    fake.write_bytes(b"not-an-mp3")
    assert ensure_leading_silence(fake, lead_ms=350) == fake

    if shutil.which("ffmpeg"):
        src = tmp_path / "tone.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.4",
             "-c:a", "libmp3lame", "-q:a", "2", str(src)],
            check=True,
        )
        padded = ensure_leading_silence(src, lead_ms=350)
        assert padded != src and padded.exists() and padded.stat().st_size > 0
        # Second call hits cached padded file immediately
        assert ensure_leading_silence(src, lead_ms=350) == padded
