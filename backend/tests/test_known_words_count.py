from app.models import Lemma, UserLemmaKnowledge


def test_every_screen_reports_the_same_known_word_count(client, db_session):
    states = ["known", "known", "learning", "lapsed", "acquiring", "encountered"]
    lemmas = [Lemma(lemma_ar=f"كلمة{i}", lemma_ar_bare=f"كلمة{i}", gloss_en=f"w{i}", pos="noun") for i in range(len(states))]
    db_session.add_all(lemmas)
    db_session.flush()
    db_session.add_all(
        UserLemmaKnowledge(lemma_id=l.lemma_id, knowledge_state=s) for l, s in zip(lemmas, states)
    )
    db_session.commit()

    counts = {
        "stats": client.get("/api/stats").json()["known"],
        "session summary card": client.get("/api/review/session-end/none").json()["known_count"],
        "today": client.get("/api/review/today").json()["known"],
        "cefr": client.get("/api/stats/cefr").json()["known_words"],
        "analytics cefr": client.get("/api/stats/analytics").json()["cefr"]["known_words"],
    }
    assert counts == dict.fromkeys(counts, 2)
