"""Check Easy Listening clips the learner flagged with "Odd sound".

For each flagged review not yet checked, rebuild the exact clip (same text, style and speed),
voice the same text with a second Edge voice as a reference, and ask two Gemini models to
transcribe the clip and sort every departure from standard MSA into a known variant or an error.
The verdict is written to listening_reviews.odd_sound_check_json and printed.

usage: python scripts/check_odd_sounds.py [--all] [--review-id N ...]
"""
import argparse
import asyncio
import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import edge_tts
import httpx

from app.config import settings
from app.database import SessionLocal
from app.models import ListeningItem, ListeningReview
from app.services import listening_ladder as ladder
from app.services.tts import free_generate_and_cache

JUDGES = ("gemini-4-neon", "gemini-4-argon")
REFERENCE_VOICE = "ar-AE-FatimaNeural"

PROMPT = """A learner of Modern Standard Arabic heard clip X (a text-to-speech voice) and felt that a sound in it was wrong.
Clip R is the same text read by a different voice, for comparison. The intended text, fully vowelled, is:
{text}
(A sukun on a final letter means no final vowel; ة with sukun or هْ is pausal -a(h).)
Transcribe clip X in IPA from what you actually hear, not from the spelling. Then list every sound in X that departs from
standard MSA for this text. For each, decide:
- "variant": a recognised realisation that educated speakers use when reading MSA (name where: e.g. Hijazi [zˤ] for ظ,
  Egyptian [g] for ج, a lightly articulated or approximant-like غ) — the learner should get used to it;
- "error": a different phoneme or a garbled, missing or extra sound that a native listener would hear as wrong.
Ignore vowel length, stress, speed and voice quality. If nothing departs from the standard, return an empty list.
Reply as JSON: {{"ipa": "...", "departures": [{{"word": "Arabic word", "standard": "IPA", "heard": "IPA", "kind": "variant|error", "note": "short"}}]}}"""


def _audio_part(path: Path) -> dict:
    return {"inline_data": {"mime_type": "audio/mpeg", "data": base64.b64encode(path.read_bytes()).decode()}}


async def _judge(cl: httpx.AsyncClient, model: str, text: str, clip: Path, reference: Path) -> dict:
    parts = [{"text": PROMPT.format(text=text)}, {"text": "CLIP X"}, _audio_part(clip), {"text": "CLIP R"}, _audio_part(reference)]
    for _ in range(3):
        try:
            r = await cl.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": settings.gemini_key},
                json={"contents": [{"parts": parts}], "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}},
                timeout=300,
            )
            if r.status_code == 200:
                return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except (httpx.HTTPError, KeyError, ValueError):
            pass
        await asyncio.sleep(5)
    return {"error": "judge failed"}


def verdict(results: dict) -> str:
    """error only when both judges hear an error; a variant or a split is reported as such."""
    kinds = [{d.get("kind") for d in r.get("departures", [])} for r in results.values() if "error" not in r]
    if len(kinds) < len(results):
        return "unchecked"
    if all("error" in k for k in kinds):
        return "error"
    if any("error" in k for k in kinds):
        return "judges_disagree"
    if any(k for k in kinds):
        return "variant"
    return "standard"


async def check(reviews: list[dict], workdir: Path) -> dict[int, dict]:
    out = {}
    async with httpx.AsyncClient() as cl:
        for rv in reviews:
            clip = await free_generate_and_cache(rv["voice_text"], rate=f"{rv['rate']:+d}%")
            reference = workdir / f"odd_ref_{rv['id']}.mp3"
            await edge_tts.Communicate(rv["voice_text"], REFERENCE_VOICE, rate=f"{rv['rate']:+d}%").save(str(reference))
            results = dict(zip(JUDGES, await asyncio.gather(
                *[_judge(cl, m, rv["voice_text"], Path(clip), reference) for m in JUDGES])))
            out[rv["id"]] = {"checked_at": datetime.now(timezone.utc).isoformat(), "verdict": verdict(results),
                             "voice_text": rv["voice_text"], "judges": results}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="re-check reviews that already have a verdict")
    ap.add_argument("--review-id", type=int, action="append", default=[])
    a = ap.parse_args()

    db = SessionLocal()
    q = db.query(ListeningReview, ListeningItem).join(ListeningItem, ListeningItem.id == ListeningReview.item_id)
    if a.review_id:
        q = q.filter(ListeningReview.id.in_(a.review_id))
    else:
        q = q.filter(ListeningReview.odd_sound.is_(True))
        if not a.all:
            q = q.filter(ListeningReview.odd_sound_check_json.is_(None))
    reviews = [{
        "id": rv.id, "rate": rv.rate, "arabic": item.arabic_text, "english": item.english_text,
        "voice_text": ladder.speech_text(item, "spoken" if (rv.features_json or {}).get("spoken") else "full"),
    } for rv, item in q.all()]
    db.close()
    if not reviews:
        print("No flagged clips to check.")
        return

    workdir = Path("/tmp/odd_sound_refs")
    workdir.mkdir(exist_ok=True)
    results = asyncio.run(check(reviews, workdir))

    db = SessionLocal()
    for rid, res in results.items():
        db.get(ListeningReview, rid).odd_sound_check_json = res
    db.commit()
    db.close()

    for rv in reviews:
        res = results[rv["id"]]
        print(f"\n#{rv['id']} {rv['arabic']}  ({rv['english']})  -> {res['verdict']}")
        for model, r in res["judges"].items():
            for d in r.get("departures", []):
                print(f"  {model}: {d.get('word')} {d.get('standard')} -> {d.get('heard')} [{d.get('kind')}] {d.get('note', '')}")


if __name__ == "__main__":
    main()
