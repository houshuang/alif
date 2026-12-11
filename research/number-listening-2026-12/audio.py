"""Edge clips (cached by voice, rate and text) and a blind digit check of them."""
import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path

import edge_tts
import httpx

AUDIO = Path(os.environ.get("NL_AUDIO", Path(__file__).resolve().parent / "audio"))
JUDGE = "gemini-4-neon"


def clip_name(voice: str, text: str, rate: str = "+0%") -> str:
    return hashlib.sha256(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16] + ".mp3"


async def make_clips(jobs: set[tuple[str, str]], rate: str = "+0%") -> None:
    AUDIO.mkdir(exist_ok=True)
    sem = asyncio.Semaphore(6)

    async def one(voice: str, text: str) -> None:
        path = AUDIO / clip_name(voice, text, rate)
        if path.exists() and path.stat().st_size:
            return
        async with sem:
            for attempt in range(5):
                try:
                    data = b""
                    async for c in edge_tts.Communicate(text, f"{voice}Neural", rate=rate, proxy=os.environ.get("HTTPS_PROXY")).stream():
                        if c["type"] == "audio":
                            data += c["data"]
                    if data:
                        path.write_bytes(data)
                        return
                except Exception as exc:
                    if attempt == 4:
                        raise RuntimeError(f"{voice}: {text}") from exc
                await asyncio.sleep(2 * (attempt + 1))
            raise RuntimeError(f"no audio: {voice}: {text}")

    await asyncio.gather(*(one(v, t) for v, t in sorted(jobs)))


PROMPT = """Each clip is Arabic speech containing one number, year, decade, century or year range. Clips are unrelated.
For each clip, in order, write what you hear: "digits" = the number in Western digits only (a year as 1948, a
range as 1914-1918, a decade as its first year when the century is said (1980) or the tens alone when it is
not (80), a century as its ordinal (19)), and "heard" = a transcription in Arabic letters with short vowels.
Do not correct the speaker; if a number word is garbled or ambiguous, put "?" in digits. Return a JSON array of
{"i": clip index, "digits": str, "heard": str}."""


async def listen(files: list[str], batch: int = 12) -> dict[str, dict]:
    sem = asyncio.Semaphore(8)
    out: dict[str, dict] = {}

    async def run(client: httpx.AsyncClient, group: list[str]) -> None:
        parts: list[dict] = [{"text": PROMPT}]
        for i, f in enumerate(group):
            parts += [{"text": f"Clip {i}"}, {"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode((AUDIO / f).read_bytes()).decode()}}]
        async with sem:
            for attempt in range(4):
                r = await client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{JUDGE}:generateContent",
                                      headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=240,
                                      json={"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json"}})
                try:
                    r.raise_for_status()
                    rows = json.loads(r.json()["candidates"][0]["content"]["parts"][-1]["text"])
                    if sorted(x["i"] for x in rows) == list(range(len(group))):
                        for x in rows:
                            out[group[x["i"]]] = x
                        return
                except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
                    if attempt == 3:
                        print("judge failed:", type(exc).__name__, r.status_code, r.text[:200])
                await asyncio.sleep(4 * (attempt + 1))

    async with httpx.AsyncClient() as client:
        await asyncio.gather(*(run(client, files[i:i + batch]) for i in range(0, len(files), batch)))
    return out
