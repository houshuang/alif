"""Listening Ladder: pure listening on sentences of well-known words, kept near 80% understood by ear.

Design and readouts: research/listening-ladder-2026-12/README.md. The lane is scheduling-inert:
it reads FSRS stability to judge how well words are known, and never writes lemmas, ULK, FSRS,
acquisition or sentence rows.
"""
from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import ListeningItem, ListeningReview, ListeningState, UserLemmaKnowledge
from app.services import arabic_voice
from app.services.interaction_logger import log_interaction

FEATURE_VERSION = 1

# Edge speech rates offered, slowest first; the slower rate wins a tie.
RATES = (-30, -20, -10, 0)
TARGET_P = 0.8
TARGET_OFFSET = math.log(TARGET_P / (1 - TARGET_P))
# Each group of five cards: three at the target, one easier check and one harder stretch,
# so reviews cover the whole success curve and the target itself can be tested
# (learner request, 2026-12-04). Cards keep this order instead of easiest first.
SLOT_TARGETS = (0.8, 0.92, 0.8, 0.6, 0.8)


def _offset(p: float) -> float:
    return math.log(p / (1 - p))
INITIAL_THETA = 1.0
RECENT_DAYS = 2
WEAK_DAYS = 60.0
NEW_DAYS = 30.0
# Keep served sentences short so listening stays fast-paced across varied vocabulary,
# tenses and rates rather than stretching into 8-12 word working-memory loads (learner, 2026-12-06).
MAX_SERVED_WORDS = 6
MAX_SERVED_WORDS_ENV = "ALIF_LISTENING_MAX_WORDS"


def max_served_words() -> int:
    raw = os.environ.get(MAX_SERVED_WORDS_ENV)
    if raw is None or not raw.strip():
        return MAX_SERVED_WORDS
    try:
        return int(raw.strip())
    except ValueError:
        return MAX_SERVED_WORDS


def _item_word_count(item: ListeningItem) -> int:
    feat = item.features_json or {}
    if feat.get("n_words") is not None:
        return int(feat["n_words"])
    return len(item.words_json or [])

# Hand-set version-1 weights on the logit scale; refit from listening_reviews once there is data.
DIFFICULTY_WEIGHTS = {
    "bias": -1.0,
    "n_syllables": 0.09,
    "n_weak": 0.30,
    "n_new": 0.50,
    "n_form_changes": 0.15,
    "n_clitics": 0.08,
    "n_wasl": 0.15,
    "n_sun": 0.05,
    "n_pauses": -0.05,
    "log_times_heard": -0.35,
    "rate_steps": 0.40,  # per 10 percentage points faster than the slowest rate
    "spoken": 0.0,  # unknown until refit: easier (fewer syllables) or harder (unfamiliar)?
}

OUTCOME_SCORES = {"ear": 1.0, "ear_checked": 1.0, "partial": 0.5, "text": 0.0, "none": 0.0, "too_hard": 0.0}
# Not understood even when reading: a fault of the sentence, not of listening. It leaves the
# level unchanged and retires the item (learner decision, 2026-12-04).
NOT_A_LISTENING_OUTCOME = {"too_hard"}

_SHORT_VOWELS = re.compile("[ً-ِٰ]")
_DIACRITICS = re.compile("[ً-ٰٟـ]")
_PUNCT_INSIDE = re.compile("[،,؛;:]")
_SUN = set("تثدذرزسشصضطظلن")
_PREFIXES = "وفبلك"
_PRONOUN_SUFFIXES = ("هما", "كما", "هم", "هن", "كم", "كن", "نا", "ها", "ه", "ك", "ي")
_VOWEL_END = re.compile("[ً-ِ]$")


def _bare(text: str) -> str:
    text = _DIACRITICS.sub("", text)
    text = re.sub("[^ء-ي]", "", text)
    return re.sub("[أإآٱ]", "ا", text).replace("ى", "ي")


def _split_clitics(bare: str, lemma_bare: str) -> tuple[int, str, int]:
    """(prefix count, stem, pronoun suffix count) for a bare token, guided by its lemma."""
    lemma = _bare(lemma_bare)
    prefixes = 0
    stem = bare
    if stem.startswith("لل") and not lemma.startswith("ل"):  # لِلْ = li- + al- with the alif dropped
        stem = stem[2:]
        prefixes = 1
    while len(stem) > 2 and stem[0] in _PREFIXES and not stem.startswith(lemma) and prefixes < 2:
        rest = stem[1:]
        # A real prefix leaves al- or the lemma's first letter near the start (after any
        # imperfect/participle prefix); otherwise the letter belongs to the word (بُيُوت).
        if not (rest.startswith("ال") or (lemma and lemma[0] in rest[:3])):
            break
        stem = rest
        prefixes += 1
    if stem.startswith("ال") and not lemma.startswith("ال"):
        stem = stem[2:]
    suffixes = 0
    for suffix in _PRONOUN_SUFFIXES:
        if stem.endswith(suffix) and len(stem) - len(suffix) >= 2 and not stem == lemma:
            base = stem[: -len(suffix)]
            if base == lemma or base.endswith("ت") and base[:-1] + "ة" == lemma or base.startswith(lemma[:-1]):
                stem = base
                suffixes = 1
            break
    return prefixes, stem, suffixes


def static_features(words: list[dict], arabic_text: str) -> dict:
    """Features fixed by the sentence itself; `words` as stored in ListeningItem.words_json."""
    n_form_changes = n_clitics = n_wasl = n_sun = n_content = 0
    previous_surface = None
    for word in words:
        surface = word["surface"]
        bare = _bare(surface)
        if word.get("status") in ("firm", "known") and word.get("lemma_bare"):
            n_content += 1
            prefixes, stem, suffixes = _split_clitics(bare, word["lemma_bare"])
            n_clitics += prefixes + suffixes
            lemma = _bare(word["lemma_bare"])
            if stem.endswith("ا") and stem[:-1] in (lemma, lemma.replace("ة", "ت")):
                stem = stem[:-1]  # accusative tanwin alif: كِتَاباً is still the citation form
            if stem != lemma and stem != lemma.replace("ة", "ت"):
                n_form_changes += 1
        unvowelled_start = _DIACRITICS.sub("", surface)
        if previous_surface is not None and unvowelled_start.startswith("ا"):
            if _VOWEL_END.search(re.sub("[^؀-ۿ]", "", previous_surface)):
                n_wasl += 1
        start = bare
        while len(start) > 3 and start[0] in _PREFIXES and start[1:].startswith(("ال", "ل")):
            start = start[1:]
            break
        if (start.startswith("ال") and len(start) > 2 and start[2] in _SUN) or (
            start.startswith("لل") and len(start) > 2 and start[2] in _SUN
        ):
            n_sun += 1
        previous_surface = surface
    body = arabic_text.strip().rstrip(".!؟?،,")
    return {
        "version": FEATURE_VERSION,
        "n_words": len(words),
        "n_syllables": len(_SHORT_VOWELS.findall(arabic_text)),
        "n_content": n_content,
        "n_form_changes": n_form_changes,
        "n_clitics": n_clitics,
        "n_wasl": n_wasl,
        "n_sun": n_sun,
        "n_pauses": len(_PUNCT_INSIDE.findall(body)),
    }


def _stability(card) -> float:
    if isinstance(card, str):
        try:
            card = json.loads(card)
        except ValueError:
            card = None
    return float((card or {}).get("stability") or 0.0)


def stability_map(db: Session, lemma_ids: set[int]) -> dict[int, float]:
    if not lemma_ids:
        return {}
    rows = db.query(UserLemmaKnowledge.lemma_id, UserLemmaKnowledge.fsrs_card_json).filter(
        UserLemmaKnowledge.lemma_id.in_(lemma_ids)
    )
    return {lid: _stability(card) for lid, card in rows}


def content_lemma_ids(item: ListeningItem) -> list[int]:
    return [w["lemma_id"] for w in item.words_json if w.get("status") in ("firm", "known") and w.get("lemma_id")]


# "spoken" plays content words without their final case vowel, as MSA interviews and podcasts
# mostly do; "full" keeps every ending, as news reading and audiobooks do (learner, 2026-12-04).
STYLES = ("full", "spoken")
_FINAL_CASE_MARKS = "\u064c\u064d\u064e\u064f\u0650"
_VERB_PERSON_T = re.compile("(?:\u0652|ي)ت[\u064e\u064f\u0650]$")  # ذَهَبْتُ, نَسِيتُ; not -ātun
_FINAL_CASE = re.compile("[\u064c\u064d\u064e\u064f\u0650]$")
_TRAILING_NON_ARABIC = re.compile("[^\u0600-\u06ff]+$|[\u060c\u061b\u061f\u06d4]+$")


def _drop_case(token: str, lemma_bare: str | None = None) -> str:
    match = _TRAILING_NON_ARABIC.search(token)
    word, tail = (token[: match.start()], match.group(0)) if match else (token, "")
    if word.endswith(("\u064b", "\u064bا", "ا\u064b")):  # -an (أَيْضًا, كِتَابًا) is kept in speech
        return token
    # -tu "I", -ta/-ti "you" (ت after a sukun or ī, which the dictionary form lacks) keep their vowel:
    # it carries person (ذَهَبْتُ is not ذَهَبْتْ). A noun's own ت (بَيْتُ) and the -āt plural do not.
    if lemma_bare and _VERB_PERSON_T.search(word) and not _bare(lemma_bare).endswith(("ت", "ة")):
        return token
    if len(word) > 1 and word.endswith("\u0651") and _FINAL_CASE.search(word[:-1]):
        return word[:-2] + "\u0651" + tail  # case mark written before the shadda (حَقٌّ)
    if _FINAL_CASE.search(word):
        word = word[:-1]
        if not word.endswith("\u0651"):
            word += "\u0652"
    return word + tail


def _keeps_vowel(word: str, lemma_bare: str | None) -> bool:
    """Endings whose vowel carries meaning or is misheard without it: -ka / -ki "you" (gender),
    the feminine plural -na (كَتَبْنَ), and a final shadda (أَحَبَّ)."""
    lemma = _bare(lemma_bare or "")
    if lemma_bare and _bare(word).endswith("ك") and not lemma.endswith("ك"):
        return True
    if lemma_bare and word.endswith("\u0652نَ") and not lemma.endswith("ن"):
        return True
    return word.rstrip(_FINAL_CASE_MARKS + "\u064b").endswith("\u0651")


def _spoken_word(word: str, lemma_bare: str | None) -> str:
    """One content word without its case ending, as said mid-sentence in spontaneous speech."""
    base = word.rstrip(_FINAL_CASE_MARKS + "\u064b\u0652")
    if base.endswith("ة"):
        # ة with a plain vowel is X of Y (no al-, no tanwīn): -at (سَيَّارَةْ أَخِي, which the voice reads
        # sayyārat). With tanwīn it is indefinite: -a(h), -an included (هَدِيَّةً → هَدِيَّهْ).
        tanwin = any(m in word[len(base):] for m in "\u064c\u064d\u064b")
        return base[:-1] + ("ه" if tanwin else "ة") + "\u0652"
    if "\u064b" in word[-3:] and word.rstrip("\u064b").endswith("ى"):
        return word.replace("\u064b", "\u064e")  # مَقْهًى → maqhā
    if _drop_case(word, lemma_bare) == word:
        return word
    return arabic_voice.pausal(word)


def spoken_text(item: ListeningItem) -> str:
    """The sentence with case endings dropped on content words; particles keep their vowels.

    Endings stay on al- words and on a word before al-: the voice cannot drop them without
    restarting the al- word with a glottal stop (istamaʿa ʾaṭ-ṭabīb), and fluent speakers link
    into al- with the vowel anyway. Measured in research/listening-ladder-2026-12/voice-text/README.md.
    """
    words = item.words_json
    tokens = item.arabic_text.split()
    out, index = [], 0
    for position, token in enumerate(tokens):
        if re.search("[\u0621-\u064a]", token):
            info = words[index] if index < len(words) else {}
            head, rest = arabic_voice.split_head(token)
            word, tail = arabic_voice.split_tail(rest)
            following = arabic_voice.split_head(tokens[position + 1])[1] if position + 1 < len(tokens) else ""
            if (
                info.get("status") in ("firm", "known")
                and not (arabic_voice.has_article(word) or word.startswith("لِل"))
                and not (following.startswith("ال") and arabic_voice.has_article(following))
                and not _keeps_vowel(word, info.get("lemma_bare"))
            ):
                token = head + _spoken_word(word, info.get("lemma_bare")) + tail
            index += 1
        out.append(token)
    return " ".join(out)


def speech_text(item: ListeningItem, style: str) -> str:
    """The text sent to the voice: the style's endings, then pausal forms and tanwīn respelled."""
    return arabic_voice.for_voice(spoken_text(item) if style == "spoken" else item.arabic_text)


def card_style(item: ListeningItem) -> str:
    """Alternates per item and per hearing, so each sentence is heard both ways over time."""
    return STYLES[(item.id + (item.times_heard or 0)) % 2]


def live_features(item: ListeningItem, stabilities: dict[int, float], rate: int, style: str = "full") -> dict:
    lemma_ids = content_lemma_ids(item)
    return {
        **item.features_json,
        "n_weak": sum(1 for lid in lemma_ids if stabilities.get(lid, 0.0) < WEAK_DAYS),
        "n_new": sum(1 for lid in lemma_ids if stabilities.get(lid, 0.0) < NEW_DAYS),
        "times_heard": item.times_heard or 0,
        "rate": rate,
        "spoken": 1 if style == "spoken" else 0,
    }


def difficulty(features: dict) -> float:
    w = DIFFICULTY_WEIGHTS
    return (
        w["bias"]
        + sum(w[name] * features.get(name, 0) for name in (
            "n_syllables", "n_weak", "n_new", "n_form_changes", "n_clitics", "n_wasl", "n_sun", "n_pauses"))
        + w["log_times_heard"] * math.log1p(features.get("times_heard", 0))
        + w["rate_steps"] * (features.get("rate", RATES[0]) - RATES[0]) / 10
        + w["spoken"] * features.get("spoken", 0)
    )


def probability(theta: float, d: float) -> float:
    return 1 / (1 + math.exp(-(theta - d)))


def step_size(reviews: int) -> float:
    """Large while the level is being found, smaller once there is evidence."""
    return max(0.2, 0.8 / math.sqrt(1 + reviews / 8))


def get_state(db: Session) -> ListeningState:
    state = db.get(ListeningState, 1)
    if state is None:
        state = ListeningState(id=1, theta=INITIAL_THETA, reviews=0)
        db.add(state)
        db.flush()
    return state


def _naive_utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def select_cards(db: Session, limit: int = 5, exclude: set[int] | None = None, now: datetime | None = None) -> dict:
    """Item × rate pairs for the current level, one per slot target in SLOT_TARGETS."""
    now = now or _naive_utcnow()
    state = db.get(ListeningState, 1)
    theta = state.theta if state else INITIAL_THETA
    target = theta - TARGET_OFFSET
    items = [
        i for i in db.query(ListeningItem).filter(ListeningItem.retired_at.is_(None))
        if not exclude or i.id not in exclude
    ]
    cap = max_served_words()
    if cap > 0:
        short_items = [i for i in items if _item_word_count(i) <= cap]
        if len(short_items) >= min(limit, len(items)):
            items = short_items
    cutoff = now - timedelta(days=RECENT_DAYS)
    fresh = [i for i in items if not i.last_heard_at or i.last_heard_at < cutoff]
    pool = fresh if len(fresh) >= limit else sorted(items, key=lambda i: i.last_heard_at or datetime.min)
    stabilities = stability_map(db, {lid for i in pool for lid in content_lemma_ids(i)})
    options = {
        item.id: (item, [(rate, difficulty(live_features(item, stabilities, rate, card_style(item)))) for rate in RATES])
        for item in pool
    }

    def best_for(item_rates, target_d):
        # Gentle preference for the slower rate only on near-ties so difficulty can climb via rate
        # once sentence length is capped.
        return min(
            ((abs(d - target_d) + 0.01 * (rate - RATES[0]) / 10, rate, d) for rate, d in item_rates),
            key=lambda row: row[0],
        )

    n_slots = min(limit, len(options))
    # Assign hardest target slots first (0.6 -> 0.8 -> 0.92) so earlier 0.8 slots do not
    # steal the stretch item and 0.92 always lands strictly easier than 0.8 when length is capped,
    # while returning cards in SLOT_TARGETS order.
    slot_order = sorted(
        range(n_slots),
        key=lambda s: (SLOT_TARGETS[s % len(SLOT_TARGETS)], s),
    )
    chosen_by_slot: dict[int, tuple] = {}
    used: set[int] = set()
    for slot in slot_order:
        slot_target = SLOT_TARGETS[slot % len(SLOT_TARGETS)]
        slot_d = theta - _offset(slot_target)
        candidates = []
        for item_id, (_, rates) in options.items():
            if item_id not in used:
                cost, rate, d = best_for(rates, slot_d)
                candidates.append((cost, item_id, rate, d))
        _, item_id, rate, d = min(candidates)
        used.add(item_id)
        chosen_by_slot[slot] = (options[item_id][0], rate, d, slot_target)
    chosen = [chosen_by_slot[s] for s in range(n_slots)]
    fresh_ids = {i.id for i in fresh}
    near = sum(1 for item_id, (_, rates) in options.items()
               if item_id in fresh_ids and best_for(rates, target)[0] < 0.75)
    return {
        "theta": round(theta, 3),
        "target_difficulty": round(target, 3),
        "supply_near_level": near,
        "cards": [
            {
                "item_id": item.id,
                "arabic_text": item.arabic_text,
                "english_text": item.english_text,
                "words": [{"surface": w["surface"], "lemma_id": w.get("lemma_id")} for w in item.words_json],
                "rate": rate,
                "difficulty": round(d, 3),
                "predicted_p": round(probability(theta, d), 3),
                "slot_target": slot_target,
                "style": card_style(item),
            }
            for item, rate, d, slot_target in chosen
        ],
    }


def record_review(
    db: Session,
    *,
    item_id: int,
    outcome: str,
    rate: int,
    replays: int = 0,
    missed_lemma_ids: list[int] | None = None,
    response_ms: int | None = None,
    client_review_id: str | None = None,
    style: str = "full",
    odd_sound: bool = False,
    now: datetime | None = None,
) -> dict:
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}")
    if outcome not in OUTCOME_SCORES:
        raise ValueError(f"unknown outcome {outcome!r}")
    if rate not in RATES:
        raise ValueError(f"unknown rate {rate}")
    if client_review_id:
        done = db.query(ListeningReview).filter(ListeningReview.client_review_id == client_review_id).first()
        if done:
            return {"theta": done.theta_after, "duplicate": True}
    item = db.get(ListeningItem, item_id)
    if item is None:
        raise LookupError(item_id)
    now = now or _naive_utcnow()
    state = get_state(db)
    features = live_features(item, stability_map(db, set(content_lemma_ids(item))), rate, style)
    d = difficulty(features)
    p = probability(state.theta, d)
    score = OUTCOME_SCORES[outcome]
    theta_before = state.theta
    if outcome in NOT_A_LISTENING_OUTCOME:
        item.retired_at = now
    else:
        state.theta = theta_before + step_size(state.reviews) * (score - p)
        state.reviews += 1
    state.updated_at = now
    item.times_heard = (item.times_heard or 0) + 1
    item.last_heard_at = now
    db.add(ListeningReview(
        item_id=item.id, client_review_id=client_review_id, reviewed_at=now, outcome=outcome, score=score,
        rate=rate, replays=replays, missed_lemma_ids_json=missed_lemma_ids or None,
        theta_before=theta_before, theta_after=state.theta, difficulty=d, predicted_p=p,
        features_json=features, response_ms=response_ms, odd_sound=odd_sound,
    ))
    db.commit()
    log_interaction(
        event="listening_ladder_review", item_id=item.id, outcome=outcome, rate=rate, replays=replays,
        difficulty=round(d, 3), predicted_p=round(p, 3), theta_before=round(theta_before, 3),
        theta_after=round(state.theta, 3), missed_lemma_ids=missed_lemma_ids or [], odd_sound=odd_sound,
    )
    return {"theta": state.theta, "duplicate": False}


def stats(db: Session, now: datetime | None = None) -> dict:
    now = now or _naive_utcnow()
    state = db.get(ListeningState, 1)
    recent = db.query(ListeningReview).order_by(ListeningReview.id.desc()).limit(50).all()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "theta": state.theta if state else INITIAL_THETA,
        "reviews": state.reviews if state else 0,
        "today": db.query(ListeningReview).filter(ListeningReview.reviewed_at >= today).count(),
        "by_ear_recent": (sum(1 for r in recent if r.score == 1.0) / len(recent)) if recent else None,
        "items": db.query(ListeningItem).filter(ListeningItem.retired_at.is_(None)).count(),
    }
