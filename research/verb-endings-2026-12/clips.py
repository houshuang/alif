"""Free Edge voice clips, cached in audio/ by voice text; and the list of everything the page says.

  backend/.venv/bin/python clips.py          make missing clips
  backend/.venv/bin/python clips.py check    blind transcription (needs GEMINI_API_KEY); add
                                             a pattern for some forms, or "sentences"
"""
import asyncio
import base64
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import edge_tts
import httpx

import content as C
from forms import table
from voice import say, voice, vowelled

HERE = Path(__file__).resolve().parent
AUDIO = HERE / "audio"
VOICE, RATE = "ar-SA-ZariyahNeural", "-30%"


def path(voice_text: str) -> Path:
    return AUDIO / (hashlib.sha256(f"{VOICE}|{RATE}|{voice_text}".encode()).hexdigest()[:12] + ".mp3")


def single_forms() -> list[str]:
    out = list(table().values()) + ["رَأَيْ{d|تُ}{r|هَا}"] + [f[0] for f in C.FORMS] + [e[0] for _, ex in C.NA_TESTS for e in ex]
    out += [e[0] for _, ex in C.WAW_RULES + C.W_RULES for e in ex] + [e[0] for g in C.WAW_SETS for e in g]
    return out + [s[0] for s in C.SAY] + [e[0] for g in C.HEAR for e in g]


def sentences() -> list[str]:
    return [side[0] for pair in C.PAIRS + C.HIM_HIS_PAIRS + C.PREPOSITION_PAIRS for side in pair] + [s[0] for s in C.SENTENCES + C.HIM_HIS]


async def make(texts: set[str]) -> None:
    AUDIO.mkdir(exist_ok=True)
    gate = asyncio.Semaphore(12)

    async def one(text: str) -> None:
        async with gate:
            for attempt in range(4):
                try:
                    data = b""
                    async for c in edge_tts.Communicate(text, VOICE, rate=RATE, proxy=os.environ.get("HTTPS_PROXY")).stream():
                        if c["type"] == "audio":
                            data += c["data"]
                    if data:
                        path(text).write_bytes(data)
                        return
                except Exception:
                    if attempt == 3:
                        raise
                await asyncio.sleep(1 + attempt)

    await asyncio.gather(*(one(t) for t in texts if not path(t).exists()))


PROMPT = ("Each numbered clip is a short piece of careful Modern Standard Arabic. Transcribe exactly what you HEAR in Latin "
          "transliteration, marking long vowels (ā ī ū), aw/ay, doubled consonants, ʾ for hamza, ʿ for ayn, and any final "
          'short vowel. Do not guess from grammar. Reply as JSON: [{"n":N,"heard":"..."}]')


async def check(only: str = "") -> None:
    expected: dict[str, str] = {}
    for markup in single_forms():
        if " " not in markup and re.search(only, vowelled(markup)):
            expected[voice(markup)] = say(markup)
    if only in ("sentences", "himhis"):  # listed in full, to compare by eye
        expected = {voice(m): vowelled(m) for m in (sentences() if only == "sentences" else [x[0] for p in C.HIM_HIS_PAIRS for x in p] + [x[0] for x in C.HIM_HIS])}
    items = list(expected.items())
    gate = asyncio.Semaphore(16)
    batches = [items[i:i + 5] for i in range(0, len(items), 5)]

    async def one(client: httpx.AsyncClient, batch: list) -> list:
        parts: list = [{"text": PROMPT}]
        for n, (text, _) in enumerate(batch):
            data = base64.b64encode(path(text).read_bytes()).decode()
            parts += [{"text": f"Clip {n}"}, {"inlineData": {"mimeType": "audio/mp3", "data": data}}]
        for attempt in range(2):
            try:
                async with gate:
                    r = await client.post(
                        "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-neon:generateContent",
                        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=45,
                        json={"contents": [{"parts": parts}], "generationConfig": {
                            "responseMimeType": "application/json", "thinkingConfig": {"thinkingLevel": "low"}}})
            except httpx.TimeoutException:
                continue
            if r.status_code == 200:
                got = {int(x["n"]): x["heard"] for x in json.loads(r.json()["candidates"][0]["content"]["parts"][-1]["text"])}
                return [(t, e, got.get(n, "")) for n, (t, e) in enumerate(batch)]
            await asyncio.sleep(2)
        return [(t, e, "not checked") for t, e in batch]

    async with httpx.AsyncClient() as client:
        rows = [row for part in await asyncio.gather(*(one(client, b) for b in batches)) for row in part]

    def norm(s: str) -> str:
        return re.sub(r"[ʾʿ'’ʼ‘`\-\s.]", "", unicodedata.normalize("NFC", s.lower()))

    bad = []
    for text, exp, heard in rows:
        full, short = norm(exp.replace("(", "").replace(")", "")), norm(re.sub(r"\(.\)", "", exp))
        if norm(heard) not in (full, short):
            bad.append((text, exp, heard))
    print(f"{len(rows) - len(bad)} of {len(rows)} forms heard as written")
    for row in bad:
        print(" | ".join(row))


if __name__ == "__main__":
    asyncio.run(make({voice(t) for t in single_forms() + sentences()}))
    print(len(list(AUDIO.glob("*.mp3"))), "clips")
    if sys.argv[1:2] == ["check"]:
        asyncio.run(check(sys.argv[2] if len(sys.argv) > 2 else ""))
