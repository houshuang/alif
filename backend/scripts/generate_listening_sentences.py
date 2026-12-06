"""Write Listening Ladder sentences from words the learner knows well.

Sentences use only words with FSRS stability >= 30 days, plus a few 7-30-day words, function words
and listed names. Every token is checked with the walk-episode Verifier, then the sentence quality
judge reviews the Arabic and English. Accepted sentences become ListeningItem rows with their
static difficulty features. Design: research/listening-ladder-2026-12/README.md.

Usage (from backend/):
  python3 scripts/generate_listening_sentences.py --count 200
  python3 scripts/generate_listening_sentences.py --if-below 40   # top up near the current level
  python3 scripts/generate_listening_sentences.py --count 20 --dry-run
  python3 scripts/generate_listening_sentences.py --if-below 40 --if-used-days 3 --count 80   # the cron call
"""
import argparse
import logging
import os
import random
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv()

from app.database import SessionLocal
from app.models import Lemma, ListeningItem, ListeningReview
from app.services import listening_ladder as ladder

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger("listening")

FIRM_DAYS = 30.0
KNOWN_DAYS = 7.0
PER_CALL = 30
MAX_WORDS = ladder.MAX_SERVED_WORDS
# Keep sentences short (3-6 words) and focus variety on vocabulary, verb tenses, and persons
# rather than long multi-clause sentences (learner request, 2026-12-06).
INITIAL_LENGTHS = {3: 0.24, 4: 0.30, 5: 0.28, 6: 0.18}
_ARABIC_LETTER = re.compile(r"[ء-ي]")

SYSTEM_PROMPT = """You write single spoken sentences for a private Arabic listening programme. One \
adult learner reads Modern Standard Arabic well but has heard little of it, so every sentence must \
use ONLY the vocabulary you are given. Sentences are heard one at a time without context: each must \
be short, crisp, complete, natural and meaningful on its own: everyday life, people, places, work, \
nature, history, feelings. Actively vary verbs, tenses (past, present, future سَـ, imperative, \
negated لَمْ/لَنْ/لَا), grammatical persons (I, you m/f, he, she, we, they), and sentence types \
(statements, questions, negatives). Avoid repeating the same scenes or verbs across sentences. \
Never write like a children's textbook and never mention language learning."""

SCHEMA = {
    "type": "object",
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"ar": {"type": "string"}, "en": {"type": "string"}},
                "required": ["ar", "en"],
            },
        }
    },
    "required": ["sentences"],
}


def used_recently(db, days: float, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    since = now - timedelta(days=days)
    return db.query(ListeningReview.id).filter(ListeningReview.reviewed_at >= since).first() is not None


def length_plan(count: int, weights: dict[int, float], rng: random.Random) -> list[int]:
    lengths = list(weights)
    return sorted(rng.choices(lengths, weights=[weights[n] for n in lengths], k=count))


def lengths_near_level(db, count: int, rng: random.Random) -> list[int]:
    """Short sentence lengths (capped at MAX_WORDS) centered near the current listening level."""
    cards = ladder.select_cards(db, limit=10)["cards"]
    current = sorted(len(c["words"]) for c in cards) or [4]
    middle = min(MAX_WORDS, current[len(current) // 2])
    if middle >= MAX_WORDS - 1:
        return length_plan(count, INITIAL_LENGTHS, rng)
    weights: dict[int, float] = {}
    for step, w in ((-1, 0.20), (0, 0.32), (1, 0.30), (2, 0.18)):
        length = max(2, min(MAX_WORDS, middle + step))
        weights[length] = weights.get(length, 0) + w
    return length_plan(count, weights, rng)


def prompt_for(
    lengths: list[int],
    firm: dict[int, Lemma],
    extra: dict[int, Lemma],
    focus: list[Lemma] | None = None,
) -> str:
    wanted = Counter(lengths)
    plan = "\n".join(f"- {n} sentences of exactly {length} Arabic words" for length, n in sorted(wanted.items()))
    vocab = "\n".join(sorted(f"{lem.lemma_ar} = {(lem.gloss_en or '').split(';')[0][:40]}" for lem in firm.values()))
    sparing = "\n".join(sorted(f"{lem.lemma_ar} = {(lem.gloss_en or '').split(';')[0][:40]}" for lem in extra.values()))
    focus_block = ""
    if focus:
        focus_lines = "\n".join(f"{lem.lemma_ar} = {(lem.gloss_en or '').split(';')[0][:40]}" for lem in focus)
        focus_block = (
            "\n\nUNDER-USED FOCUS WORDS (try to include as many of these as naturally fit, "
            "each in a different sentence, with varied verb tenses and persons):\n"
            f"{focus_lines}"
        )
    return f"""Write {len(lengths)} sentences:
{plan}

RULES
1. Every noun, verb, adjective and adverb must be an inflected form of a word in VOCABULARY, or at \
most one word per sentence from SPARING (use SPARING in about one sentence in four). Particles, \
pronouns, prepositions and conjunctions are free.
2. Count words as written units separated by spaces; attached prefixes and pronouns do not add words. \
Never exceed {MAX_WORDS} Arabic words.
3. Full vowel marks (tashkeel) on every word, including shadda and case endings.
4. No digits and no proper names.
5. "en" is a plain, faithful English translation.
6. Spread across many different verbs, tenses (past, present, future, imperative, negated), and persons.{focus_block}

VOCABULARY (Arabic = meaning):
{vocab}

SPARING:
{sparing}"""


def build_words(text: str, checked: list[dict], lemma_bare: dict[int, str]) -> list[dict]:
    """Pair the Verifier's tokens with the whitespace tokens of the text, keeping punctuation."""
    tokens = [t for t in text.split() if _ARABIC_LETTER.search(t)]
    if len(tokens) != len(checked):
        raise ValueError("token count mismatch")
    words = []
    for surface, item in zip(tokens, checked):
        status = item["status"]
        if status in ("firm", "target"):
            status = "firm"
        words.append({
            "surface": surface,
            "lemma_id": item.get("lemma_id"),
            "lemma_bare": lemma_bare.get(item.get("lemma_id")) if status == "firm" else None,
            "status": status,
        })
    return words


def acceptable(checked: list[dict]) -> bool:
    return bool(checked) and all(t["status"] in ("firm", "target", "function") for t in checked)


def generate(db, lengths: list[int], dry_run: bool) -> int:
    from scripts.generate_walk_episode import Verifier, load_vocabulary
    from app.services.llm import generate_completion, review_sentences_quality

    known, _ = load_vocabulary(db, firm_days=KNOWN_DAYS)
    firm_ids = set(load_vocabulary(db, firm_days=FIRM_DAYS)[0])
    firm = {lid: lem for lid, lem in known.items() if lid in firm_ids}
    extra = {lid: lem for lid, lem in known.items() if lid not in firm_ids}
    lemma_bare = {lid: lem.lemma_ar_bare for lid, lem in known.items()}
    verifier = Verifier(db, known, targets=[])
    existing = {t for (t,) in db.query(ListeningItem.arabic_text)}
    lemma_usage: Counter[int] = Counter()
    for (words_json,) in db.query(ListeningItem.words_json).filter(ListeningItem.retired_at.is_(None)):
        for w in words_json or []:
            lid = w.get("lemma_id")
            if lid:
                lemma_usage[int(lid)] += 1
    db.commit()  # read phase over: hold no transaction during the model calls
    logger.info("vocabulary: %d firm, %d sparing; writing %d sentences (max %d words)",
                len(firm), len(extra), len(lengths), MAX_WORDS)

    # Rotate through least-used firm lemmas so new batches span wide vocabulary instead of repeating favourites.
    firm_by_usage = sorted(firm.values(), key=lambda lem: (lemma_usage.get(lem.lemma_id, 0), lem.lemma_id))
    focus_cursor = 0
    candidates = []
    for start in range(0, len(lengths), PER_CALL):
        chunk = lengths[start:start + PER_CALL]
        focus_slice = firm_by_usage[focus_cursor:focus_cursor + len(chunk)] if firm_by_usage else []
        focus_cursor += len(chunk)
        if focus_cursor >= len(firm_by_usage):
            focus_cursor = 0
        try:
            out = generate_completion(
                prompt_for(chunk, firm, extra, focus=focus_slice), system_prompt=SYSTEM_PROMPT, json_schema=SCHEMA,
                model_override=os.environ.get("ALIF_LISTENING_WRITER", "claude_sonnet"),
                timeout=600, task_type="listening_ladder_write",
            )
        except Exception as exc:
            logger.warning("writer failed: %s", exc)
            continue
        for s in out.get("sentences", []):
            ar, en = (s.get("ar") or "").strip(), (s.get("en") or "").strip()
            if not ar or not en or ar in existing:
                continue
            checked = verifier.check(ar, set())
            if len(checked) > MAX_WORDS:
                logger.info("rejected (too long, %dw > %dw): %s", len(checked), MAX_WORDS, ar)
                continue
            if not acceptable(checked):
                logger.info("rejected (vocabulary): %s  %s", ar,
                            [t["surface"] for t in checked if t["status"] not in ("firm", "target", "function")])
                continue
            candidates.append((ar, en, checked))
        db.rollback()  # the Verifier only reads; end its read transaction before the next call

    reviews = []
    for start in range(0, len(candidates), 25):
        group = candidates[start:start + 25]
        reviews += review_sentences_quality([{"arabic": ar, "english": en} for ar, en, _ in group])
    accepted = []
    for (ar, en, checked), verdict in zip(candidates, reviews):
        if verdict.review_completed and verdict.natural and verdict.translation_correct:
            accepted.append((ar, en, checked))
        else:
            logger.info("rejected (quality): %s  %s", ar, verdict.reason)
    logger.info("accepted %d of %d written", len(accepted), len(lengths))
    if dry_run:
        for ar, en, _ in accepted:
            print(ar, "|", en)
        return len(accepted)
    batch = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    added = 0
    for ar, en, checked in accepted:
        if ar in existing:
            continue
        try:
            words = build_words(ar, checked, lemma_bare)
        except ValueError:
            continue
        db.add(ListeningItem(arabic_text=ar, english_text=en, words_json=words,
                             features_json=ladder.static_features(words, ar),
                             feature_version=ladder.FEATURE_VERSION, batch=batch))
        existing.add(ar)
        added += 1
    db.commit()
    logger.info("stored %d listening items (batch %s)", added, batch)
    return added


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=60)
    ap.add_argument("--if-below", type=int, default=None,
                    help="only write when fewer unheard items than this sit near the current level")
    ap.add_argument("--if-used-days", type=float, default=None,
                    help="only write when the learner answered a ladder card within this many days")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    db = SessionLocal()
    try:
        if args.if_used_days is not None and not used_recently(db, args.if_used_days):
            logger.info("not used in the last %g days: nothing written", args.if_used_days)
            return
        has_items = db.query(ListeningItem).count() > 0
        if args.if_below is not None and has_items:
            near = ladder.select_cards(db, limit=1)["supply_near_level"]
            if near >= args.if_below:
                logger.info("supply fine: %d items near the level", near)
                return
            lengths = lengths_near_level(db, args.count, rng)
        else:
            lengths = length_plan(args.count, INITIAL_LENGTHS, rng)
        db.commit()
        generate(db, lengths, args.dry_run)
    finally:
        db.close()


if __name__ == "__main__":
    main()
