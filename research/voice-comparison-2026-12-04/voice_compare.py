"""Compare Arabic TTS options on accuracy (tashkeel round trip) and clarity, judged by gemini-4-neon."""
import asyncio, base64, json, os, subprocess, sys, httpx, edge_tts
sys.path.insert(0, "/opt/alif/backend")
sys.path.insert(0, "/tmp")
from app.config import settings
from compare_funcs import compare

OUT = "/tmp/voice_compare"; os.makedirs(OUT, exist_ok=True)
SENTS = {
 "62287": "بِسَبَبِ تَقْلِيدِ الْقِرْدِ لِلنَّادِلِ، طَرُفَ مَشْهَدُ الْمُسَلْسَلِ الْفُكَاهِيِّ.",
 "43568": "أَدَارَ الرَّجُلُ رَأْسَهُ نَحْوَ الصَّوْتِ فِي السَّاحَةِ.",
 "59552": "بَعْدَ عَدَاوَةٍ، سَالَمَ الطَّالِبُ الْخَطِيبَ، وَتَبَادَلَا تَحِيَّةً حَضَارِيَّةً فِي الْبَلْدَةِ.",
 "60923": "بَدَأَتْ جَلْسَةُ الجَمْعِيَّةِ مُبَكِّراً، وَوَقَفَ العُضْوُ مُتَفَحِّصًا الرَّسَائِلَ عَلَى هَاتِفِهِ.",
}
TEACHER_LONG = ("Read the following Modern Standard Arabic sentence aloud slowly and very clearly, like a patient teacher "
           "reading to a beginner. Pronounce every short vowel, shadda, tanwin and case ending exactly as written in the "
           "diacritics, keep the words distinct, and do not use any dialect.")
MURATTAL_LONG = ("Read the following Arabic sentence aloud in the calm, measured, precise manner of a Quran reciter reading "
            "murattal (without melody and without tajwid elongation), slowly, pronouncing every short vowel and case "
            "ending exactly as written in the diacritics.")
TEACHER = "[slowly and very clearly, like a patient teacher]"
MURATTAL = "[slowly and precisely, like a calm Quran recitation without melody]"
JUDGE = ("You are a phonetic transcriber of Arabic. Line 1: transcribe this audio exactly as pronounced, with full tashkeel "
         "on every word including case endings as spoken (sukun if a final vowel is not pronounced). Do not correct. "
         "Line 2: 'CLARITY n/5: reason' for a beginner listener (speed, distinctness of consonants and vowels, naturalness).")

def to_mp3(pcm: bytes, path: str):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0",
                    "-c:a", "libmp3lame", "-b:a", "64k", path], input=pcm, check=True)

async def edge(text, voice, rate, path):
    b = b""
    async for c in edge_tts.Communicate(text, voice, rate=rate).stream():
        if c["type"] == "audio": b += c["data"]
    open(path, "wb").write(b)

async def gemini_tts(cl, text, style, voice, path):
    body = {"contents": [{"parts": [{"text": f"{style} {text}"}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    r = await cl.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent",
                      params={"key": settings.gemini_key}, json=body, timeout=180)
    r.raise_for_status()
    part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    to_mp3(base64.b64decode(part["data"]), path)

async def openai_tts(cl, text, path):
    r = await cl.post("https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {settings.openai_key}"},
                      json={"model": "gpt-4o-mini-tts", "voice": "onyx", "input": text, "instructions": TEACHER_LONG,
                            "response_format": "mp3"}, timeout=180)
    r.raise_for_status()
    open(path, "wb").write(r.content)

SYSTEMS = {
    "gemini-teacher": lambda cl, t, p: gemini_tts(cl, t, TEACHER, "Charon", p),
    "gemini-murattal": lambda cl, t, p: gemini_tts(cl, t, MURATTAL, "Charon", p),
}

async def judge(cl, path):
    body = {"contents": [{"parts": [{"text": JUDGE}, {"inline_data": {"mime_type": "audio/mpeg",
            "data": base64.b64encode(open(path, "rb").read()).decode()}}]}], "generationConfig": {"temperature": 0}}
    r = await cl.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-4-neon:generateContent",
                      params={"key": settings.gemini_key}, json=body, timeout=240)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)

async def one(cl, sem, sys_name, sid, text):
    async with sem:
        path = f"{OUT}/{sid}-{sys_name}.mp3"
        try:
            if not os.path.exists(path):
                await SYSTEMS[sys_name](cl, text, path)
            verdict = await judge(cl, path)
        except Exception as e:
            return {"system": sys_name, "sid": sid, "error": f"{type(e).__name__}: " + str(getattr(getattr(e, "response", None), "text", ""))[:200]}
        lines = [l for l in verdict.splitlines() if l.strip()]
        heard = lines[0] if lines else ""
        clarity = next((l for l in lines if "CLARITY" in l.upper()), "")
        cmp = compare(text, heard)
        return {"system": sys_name, "sid": sid, "seconds": round(duration(path), 1), "heard": heard, "clarity": clarity,
                "words": len(cmp), "skeleton_ok": sum(c["skeleton_ok"] for c in cmp),
                "internal_ok": sum(c.get("internal_ok", False) for c in cmp),
                "final_ok": sum(c.get("final_ok", False) for c in cmp if not c.get("is_last")),
                "final_n": sum(1 for c in cmp if c["skeleton_ok"] and not c.get("is_last"))}

async def main():
    sem = asyncio.Semaphore(6)
    async with httpx.AsyncClient() as cl:
        res = await asyncio.gather(*[one(cl, sem, s, sid, t) for s in SYSTEMS for sid, t in SENTS.items()])
    json.dump(res, open(f"{OUT}/results.json", "w"), ensure_ascii=False, indent=1)
    for s in SYSTEMS:
        rows = [r for r in res if r["system"] == s and "error" not in r]
        errs = [r["error"] for r in res if r["system"] == s and "error" in r]
        if rows:
            w = sum(r["words"] for r in rows); sk = sum(r["skeleton_ok"] for r in rows)
            print(f"{s:16s} sec={sum(r['seconds'] for r in rows):5.1f} words={sk}/{w} "
                  f"in-word={sum(r['internal_ok'] for r in rows)}/{sk} endings={sum(r['final_ok'] for r in rows)}/{sum(r['final_n'] for r in rows)}")
            for r in rows: print("     ", r["sid"], r["clarity"][:150])
        for e in errs: print("   ERROR", e)

asyncio.run(main())
