import asyncio, base64, os, re, subprocess, sys, httpx, edge_tts
sys.path.insert(0, "/opt/alif/backend")
from app.config import settings
OUT = "/tmp/clear_proto"; os.makedirs(OUT, exist_ok=True)
SENTS = {
 "62287": "بِسَبَبِ تَقْلِيدِ الْقِرْدِ لِلنَّادِلِ، طَرُفَ مَشْهَدُ الْمُسَلْسَلِ الْفُكَاهِيِّ.",
 "43568": "أَدَارَ الرَّجُلُ رَأْسَهُ نَحْوَ الصَّوْتِ فِي السَّاحَةِ.",
}
V = "ar-SA-HamedNeural"
async def synth(text, rate, path):
    b = b""
    async for c in edge_tts.Communicate(text, V, rate=rate).stream():
        if c["type"] == "audio": b += c["data"]
    open(path, "wb").write(b)
def concat(parts, gap_ms, out):
    silence = f"{OUT}/sil{gap_ms}.mp3"
    if not os.path.exists(silence):
        subprocess.run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","anullsrc=r=24000:cl=mono","-t",str(gap_ms/1000),"-c:a","libmp3lame","-b:a","48k",silence],check=True)
    seq = []
    for p in parts: seq += [p, silence]
    lst = out + ".txt"
    open(lst,"w").write("".join(f"file '{p}'\n" for p in seq[:-1]))
    subprocess.run(["ffmpeg","-y","-loglevel","error","-f","concat","-safe","0","-i",lst,"-ar","24000","-ac","1","-c:a","libmp3lame","-b:a","48k",out],check=True)
PROMPT = ("Transcribe this Arabic audio into a precise Latin phonetic transcription of exactly what is pronounced "
          "(long vowels with macrons, case endings exactly as spoken or omitted, hyphens where words run together, "
          "full 'al-' if pronounced). Do not normalise. Second line: rate clarity for a beginner listener 1-5 and say why in one sentence.")
async def judge(cl, path):
    body = {"contents":[{"parts":[{"text":PROMPT},{"inline_data":{"mime_type":"audio/mpeg","data":base64.b64encode(open(path,"rb").read()).decode()}}]}],"generationConfig":{"temperature":0}}
    r = await cl.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-4-neon:generateContent",params={"key":settings.gemini_key},json=body,timeout=180)
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]
async def main():
    async with httpx.AsyncClient() as cl:
        for sid, text in SENTS.items():
            words = [re.sub(r"[،.؟!,]", "", w) for w in text.split()]
            parts = []
            for i, w in enumerate(words):
                p = f"{OUT}/{sid}_w{i}.mp3"; await synth(w, "-10%", p); parts.append(p)
            concat(parts, 450, f"{OUT}/{sid}-word-by-word.mp3")
            await synth(text, "-35%", f"{OUT}/{sid}-connected-slow35.mp3")
            await synth(text, "-15%", f"{OUT}/{sid}-connected-15.mp3")
            for name in ["word-by-word", "connected-slow35", "connected-15"]:
                print(sid, name, "\n", await judge(cl, f"{OUT}/{sid}-{name}.mp3"), "\n", flush=True)
asyncio.run(main())
