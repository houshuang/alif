"""Transcribe candidate texts one clip at a time. usage: tx.py file_with_lines [rate]"""
import asyncio, base64, sys, hashlib, os
sys.path.insert(0, "/Users/stian/src/alif/backend")
import httpx, edge_tts
from app.config import settings
rate = sys.argv[2] if len(sys.argv) > 2 else "-30%"
P = "Transcribe this Arabic audio exactly as pronounced, in Latin transliteration: every vowel you hear (including final and case vowels), glottal stops ʾ where audible, doubled consonants written double, a space or | where you hear a pause. Output only the transliteration."
os.makedirs("clips", exist_ok=True)
async def one(cl, sem, t):
    async with sem:
        p = f"clips/{hashlib.sha256((rate+t).encode()).hexdigest()[:16]}.mp3"
        if not os.path.exists(p):
            data = b""
            async for c in edge_tts.Communicate(t, "ar-SA-ZariyahNeural", rate=rate).stream():
                if c["type"] == "audio": data += c["data"]
            open(p, "wb").write(data)
        outs = []
        for _ in range(2):
          for attempt in range(4):
            try:
              r = await cl.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-4-neon:generateContent", params={"key": settings.gemini_key},
                json={"contents":[{"parts":[{"text":P},{"inline_data":{"mime_type":"audio/mpeg","data":base64.b64encode(open(p,"rb").read()).decode()}}]}],"generationConfig":{"temperature":0}}, timeout=240)
              break
            except httpx.HTTPError:
              await asyncio.sleep(5)
          outs.append(r.json()["candidates"][0]["content"]["parts"][0]["text"].strip() if r.status_code == 200 else str(r.status_code))
        return t, outs
async def main():
    lines = [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")]
    sem = asyncio.Semaphore(8)
    async with httpx.AsyncClient() as cl:
        for t, o in await asyncio.gather(*[one(cl, sem, t) for t in lines]):
            print(t, "→", o[0] if o[0] == o[1] else " / ".join(o))
asyncio.run(main())
