"""Moving stale stored word links (app/services/lemma_remap.py)."""
from datetime import datetime, timezone

from app.models import (
    Lemma, LemmaRemapVerdict, QuranicVerse, QuranicVerseWord, Sentence, SentenceWord, Story,
    StoryWord,
)
from app.services import lemma_remap


def _lemma(db, ar, bare, gloss, pos, forms=None):
    lem = Lemma(lemma_ar=ar, lemma_ar_bare=bare, gloss_en=gloss, pos=pos, forms_json=forms,
                gates_completed_at=datetime.now(timezone.utc))
    db.add(lem)
    db.flush()
    return lem


def _seed(db):
    day = _lemma(db, "نَهار", "نهار", "day time", "noun")
    river = _lemma(db, "نَهْر", "نهر", "river", "noun", {"plural": "أَنْهَار"})
    s = Sentence(arabic_text="جلسنا عند النهر وقت النهار", english_translation="We sat by the river by day")
    db.add(s)
    db.flush()
    sw_river = SentenceWord(sentence_id=s.id, position=2, surface_form="النهر", lemma_id=day.lemma_id)
    sw_day = SentenceWord(sentence_id=s.id, position=4, surface_form="النهار", lemma_id=day.lemma_id)
    story = Story(title_en="t", body_ar="عبر النَّهْرَ", source="imported")
    db.add_all([sw_river, sw_day, story])
    db.flush()
    stw = StoryWord(story_id=story.id, position=1, surface_form="النَّهْرَ", lemma_id=day.lemma_id,
                    gloss_en="day time")
    verse = QuranicVerse(surah=2, ayah=25, arabic_text="تَجۡرِي مِن تَحۡتِهَا ٱلۡأَنۡهَٰرُ",
                         english_translation="beneath which rivers flow")
    db.add_all([stw, verse])
    db.flush()
    qw = QuranicVerseWord(verse_id=verse.id, position=3, surface_form="ٱلۡأَنۡهَٰرُ", lemma_id=day.lemma_id)
    db.add(qw)
    db.commit()
    return day, river, sw_river, sw_day, stw, qw


def test_spelling_guards():
    assert lemma_remap.fold_quranic("ٱلۡأَنۡهَٰرُ") == "الْأَنْهَارُ"
    assert lemma_remap.fold_quranic("أَنۡهَٰرٗا") == "أَنْهَارًا"
    # كذلك spells ذلك (proclitic ك), so a link on ذلك never moves to ذُلّ.
    assert lemma_remap.spells_headword("كذلك", "ذَلِكَ")
    assert not lemma_remap.spells_headword("النهر", "نَهار")


def test_finds_moves_in_all_three_tables(db_session):
    day, river, sw_river, sw_day, stw, qw = _seed(db_session)
    moves, _ = lemma_remap.find_moves(db_session)
    got = {(m.table, m.row_id): m.new for m in moves}
    assert got == {("sentence_words", sw_river.id): river.lemma_id,
                   ("story_words", stw.id): river.lemma_id,
                   ("quranic_verse_words", qw.id): river.lemma_id}


def test_judged_moves_apply_once_and_refusals_stay(db_session, monkeypatch):
    day, river, sw_river, sw_day, stw, qw = _seed(db_session)
    calls = []

    def fake(**kw):
        calls.append(kw["prompt"])
        # The Quran plural is refused; the others are the river.
        n = kw["prompt"].count("ITEM ")
        return {"verdicts": [
            {"index": i, "word": "old" if f"ITEM {i}\n  word: ٱلۡأَنۡهَٰرُ" in kw["prompt"] else "new"}
            for i in range(n)]}

    monkeypatch.setattr("app.services.llm.generate_completion", fake)
    stats = lemma_remap.run(apply=True, reverify=False)
    assert stats["moved"] == {"sentence_words": 1, "story_words": 1}
    db_session.expire_all()
    assert db_session.get(SentenceWord, sw_river.id).lemma_id == river.lemma_id
    assert db_session.get(SentenceWord, sw_day.id).lemma_id == day.lemma_id
    st = db_session.get(StoryWord, stw.id)
    assert st.lemma_id == river.lemma_id and st.gloss_en == "river"
    assert db_session.get(QuranicVerseWord, qw.id).lemma_id == day.lemma_id
    assert db_session.query(LemmaRemapVerdict).count() == 3
    assert "We sat by the river" in calls[0]

    # A second run judges nothing new and changes nothing.
    calls.clear()
    again = lemma_remap.run(apply=True, reverify=False)
    assert calls == [] and again["candidates"] == 1 and again["refused_distinct"] == 1


def test_failed_judge_moves_nothing(db_session, monkeypatch):
    day, river, sw_river, *_ = _seed(db_session)

    def boom(**kw):
        raise RuntimeError("cli down")

    monkeypatch.setattr("app.services.llm.generate_completion", boom)
    stats = lemma_remap.run(apply=True, reverify=False)
    assert stats["approved_rows"] == 0 and stats["unjudged_distinct"] == 3
    db_session.expire_all()
    assert db_session.get(SentenceWord, sw_river.id).lemma_id == day.lemma_id
    assert db_session.query(LemmaRemapVerdict).count() == 0


def test_neither_verdict_moves_to_the_named_existing_word(db_session, monkeypatch):
    """ظُهُورِهِم is linked to ظَهَرَ "to appear"; the resolver proposes ظُهُور
    "appearance"; the judge says neither: it is ظَهْر "back" (plural), which
    exists. The link moves to ظَهْر. A name stays where it was."""
    appear = _lemma(db_session, "ظَهَرَ", "ظهر", "to appear", "verb")
    emerge = _lemma(db_session, "ظُهُورٌ", "ظهور", "appearance, emergence", "noun")
    back = _lemma(db_session, "ظَهْر", "ظهر", "back", "noun")
    s = Sentence(arabic_text="حملوا الأمتعة على ظُهُورِهِم", english_translation="They carried the bags on their backs")
    db_session.add(s)
    db_session.flush()
    sw = SentenceWord(sentence_id=s.id, position=3, surface_form="ظُهُورِهِم", lemma_id=appear.lemma_id)
    db_session.add(sw)
    db_session.commit()

    def fake(**kw):
        n = kw["prompt"].count("ITEM ")
        return {"verdicts": [{"index": i, "word": "neither", "lemma_ar": "ظَهْر", "pos": "noun",
                              "gloss_en": "back"} for i in range(n)]}

    monkeypatch.setattr("app.services.llm.generate_completion", fake)
    stats = lemma_remap.run(apply=True, reverify=False)
    assert stats["repaired_rows"] == 1
    db_session.expire_all()
    assert db_session.get(SentenceWord, sw.id).lemma_id == back.lemma_id
    v = db_session.query(LemmaRemapVerdict).one()
    assert v.approved is False and v.repair_lemma_id == back.lemma_id
    assert emerge.lemma_id != back.lemma_id


def test_neither_without_an_existing_word_changes_nothing(db_session, monkeypatch):
    day, river, sw_river, *_ = _seed(db_session)

    def fake(**kw):
        n = kw["prompt"].count("ITEM ")
        return {"verdicts": [{"index": i, "word": "neither", "lemma_ar": "نَهَرَ", "pos": "verb",
                              "gloss_en": "to scold"} for i in range(n)]}

    monkeypatch.setattr("app.services.llm.generate_completion", fake)
    stats = lemma_remap.run(apply=True, reverify=False)
    assert stats.get("repaired_rows") == 0
    db_session.expire_all()
    assert db_session.get(SentenceWord, sw_river.id).lemma_id == day.lemma_id
    assert all(v.repair_checked_at is not None and v.repair_lemma_id is None
               for v in db_session.query(LemmaRemapVerdict))


def test_same_citation_tolerates_a_missing_mark_but_not_a_contradiction():
    assert lemma_remap.same_citation("داخِلِيّ", "دَاخِلِيّ")
    assert not lemma_remap.same_citation("ظَهَرَ", "ظَهْر")
    assert not lemma_remap.same_citation("مَلِك", "مَلَكَ")
    assert not lemma_remap.same_citation("نُصْب", "نَصَبَ")


def test_a_resolved_repair_moves_rows_the_resolver_no_longer_proposes(db_session, monkeypatch):
    """نَمْلِكُ sat on مَلَل "boredom"; the judge named the verb مَلَكَ, which was
    added later. Verbs are never proposed by the resolver, so the stored rows
    are moved directly."""
    from app.models import LemmaRemapVerdict

    boredom = _lemma(db_session, "مَلَلٌ", "ملل", "boredom", "noun")
    ant = _lemma(db_session, "نَمْلَة", "نملة", "ant", "noun")
    own = _lemma(db_session, "مَلَكَ", "ملك", "to own", "verb")
    s = Sentence(arabic_text="نَمْلِكُ بيتا", english_translation="We own a house")
    db_session.add(s)
    db_session.flush()
    sw = SentenceWord(sentence_id=s.id, position=0, surface_form="نَمْلِكُ", lemma_id=boredom.lemma_id)
    db_session.add(sw)
    db_session.add(LemmaRemapVerdict(old_lemma_id=boredom.lemma_id, new_lemma_id=ant.lemma_id,
                                     surface_key=lemma_remap.surface_key("نَمْلِكُ"), approved=False,
                                     reason="neither: we own", judged_at=datetime.now(timezone.utc),
                                     repair_lemma_ar="مَلَكَ", repair_pos="verb", repair_gloss="to own"))
    db_session.commit()
    monkeypatch.setattr("app.services.llm.generate_completion",
                        lambda **kw: {"verdicts": [{"index": i, "word": "old"}
                                                   for i in range(kw["prompt"].count("ITEM "))]})
    stats = lemma_remap.run(apply=True, reverify=False)
    assert stats["repaired_rows"] == 1
    db_session.expire_all()
    assert db_session.get(SentenceWord, sw.id).lemma_id == own.lemma_id


def test_shortened_verb_after_a_particle_is_proposed_with_its_own_verdict_key(db_session):
    promise = _lemma(db_session, "وَعَدَ", "وعد", "to promise", "verb", {"present": "يَعِدُ"})
    back = _lemma(db_session, "عَادَ", "عاد", "to return", "verb", {"present": "يَعُودُ"})
    s = Sentence(arabic_text="لَمْ يَعُدْ إِلَى الْبَيْتِ", english_translation="He did not return home")
    db_session.add(s)
    db_session.flush()
    particle = SentenceWord(sentence_id=s.id, position=1, surface_form="لَمْ", lemma_id=None)
    verb = SentenceWord(sentence_id=s.id, position=2, surface_form="يَعُدْ", lemma_id=promise.lemma_id)
    # The same surface with no particle before it gives no such move.
    other = Sentence(arabic_text="يَعُدْ", english_translation="")
    db_session.add_all([particle, verb, other])
    db_session.flush()
    alone = SentenceWord(sentence_id=other.id, position=1, surface_form="يَعُدْ", lemma_id=promise.lemma_id)
    db_session.add(alone)
    db_session.commit()

    moves, _ = lemma_remap.find_moves(db_session)
    assert [(m.row_id, m.new, m.particle) for m in moves if m.particle] == [
        (verb.id, back.lemma_id, "لَمْ")]
    assert moves[0].key == (promise.lemma_id, back.lemma_id, "لَمْيَعُدْ")
