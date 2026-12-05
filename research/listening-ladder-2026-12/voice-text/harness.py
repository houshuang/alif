"""Voice-quality harness: text variants -> TTS clips -> gemini judge deviation report.
usage: harness.py VARIANT_NAME [--rate -30] [--voice edge:ar-SA-ZariyahNeural] [--repeat 1]
Variant = function(item, style) -> (expected_text, voice_text) defined in variants.py.
--voice: edge:<Edge voice name> (uses --rate), gemini:<prebuilt voice> (gemini-3.8-flash-tts with a
bracketed teacher tag) openai:<voice> (gpt-4o-mini-tts with teacher instructions)
or eleven:<voice_id>/<model_id> (ElevenLabs at speed 0.7; needs ELEVENLABS_API_KEY)."""
import asyncio, base64, json, sys, os, hashlib, argparse, subprocess
sys.path.insert(0, os.environ.get("ALIF_BACKEND", "/Users/stian/src/alif/backend")); sys.path.insert(0, os.path.dirname(__file__))
import httpx, edge_tts
from app.config import settings
from app.models import ListeningItem
import variants
ap = argparse.ArgumentParser(); ap.add_argument("variant"); ap.add_argument("--rate", default="-30"); ap.add_argument("--repeat", type=int, default=1)
ap.add_argument("--limit", type=int, default=60); ap.add_argument("--model", default="gemini-4-neon"); ap.add_argument("--items", default="items.json"); ap.add_argument("--tag", default=""); ap.add_argument("--styles", default="full,spoken")
ap.add_argument("--voice", default="edge:ar-SA-ZariyahNeural"); ap.add_argument("--out", default="")
ap.add_argument("--instr", default="teacher", help="openai instructions: teacher or exact")
a = ap.parse_args()
D = os.path.dirname(__file__); CL = f"{D}/clips"; os.makedirs(CL, exist_ok=True)
rows = json.load(open(os.path.join(D, a.items)))[: a.limit]
items = [ListeningItem(id=r["id"], arabic_text=r["arabic_text"], english_text=r["english_text"], words_json=json.loads(r["words_json"]), features_json={}, times_heard=0) for r in rows]
fn = getattr(variants, a.variant)
rate = f"{int(a.rate):+d}%"
KIND, VNAME = a.voice.split(":", 1)
TEACHER_TAG = "[slowly and very clearly, like a patient teacher]"
TEACHER_LONG = ("Read the following Modern Standard Arabic sentence aloud slowly and very clearly, like a patient teacher "
                "reading to a beginner. Pronounce every short vowel, shadda, tanwin and case ending exactly as written in the "
                "diacritics, keep the words distinct, and do not use any dialect.")
EXACT_LONG = ("Read the following Modern Standard Arabic sentence aloud slowly and very clearly, like a patient teacher "
              "reading to a beginner. Follow the diacritics exactly: say a final vowel, tanwin or case ending only where it "
              "is written. A word that ends in sukun or with no final vowel mark is said without any final vowel. Keep the "
              "words distinct and do not use any dialect.")
INSTR = {"teacher": TEACHER_LONG, "exact": EXACT_LONG}[a.instr]
SEM = asyncio.Semaphore({"edge": 4, "eleven": 2}.get(KIND, 3))
def to_mp3(pcm, path):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:0",
                    "-c:a", "libmp3lame", "-b:a", "64k", path], input=pcm, check=True)
async def synth(cl, text, p):
    if KIND == "edge":
        data = b""
        async for c in edge_tts.Communicate(text, VNAME, rate=rate).stream():
            if c["type"] == "audio": data += c["data"]
        if not data: raise RuntimeError("empty")
        open(p, "wb").write(data)
    elif KIND == "gemini":
        body = {"contents": [{"parts": [{"text": f"{TEACHER_TAG} {text}"}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VNAME}}}}}
        r = await cl.post("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash-tts:generateContent",
                          params={"key": settings.gemini_key}, json=body, timeout=180)
        r.raise_for_status()
        to_mp3(base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]), p)
    elif KIND == "openai":
        r = await cl.post("https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {settings.openai_key}"},
                          json={"model": "gpt-4o-mini-tts", "voice": VNAME, "input": text, "instructions": INSTR,
                                "response_format": "mp3"}, timeout=180)
        r.raise_for_status(); open(p, "wb").write(r.content)
    elif KIND == "eleven":
        vid, model = VNAME.split("/", 1)
        r = await cl.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}", headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
                          json={"text": text, "model_id": model, "language_code": "ar",
                                "voice_settings": {"stability": 0.85, "similarity_boost": 0.75, "style": 0.0, "speed": 0.7}}, timeout=120)
        r.raise_for_status(); open(p, "wb").write(r.content)
    else:
        raise SystemExit(f"unknown voice kind {KIND}")
async def clip(cl, text):
    key = (rate + text) if a.voice == "edge:ar-SA-ZariyahNeural" else (a.voice + rate + text + ("" if a.instr == "teacher" else a.instr))
    p = f"{CL}/{hashlib.sha256(key.encode()).hexdigest()[:16]}.mp3"
    if not os.path.exists(p):
        async with SEM:
            for attempt in range(4):
                try:
                    await synth(cl, text, p); break
                except Exception as e:
                    print("synth retry", a.voice, attempt, repr(e)[:120], file=sys.stderr); await asyncio.sleep(3 + 5 * attempt)
            else:
                raise SystemExit(f"synthesis failed for {a.voice}")
    return p
PROMPT = """You are checking a text-to-speech voice used to teach Arabic listening. For each numbered clip you get the fully vowelled Arabic text the clip SHOULD say (a sukun ْ on a final letter means no final vowel; ة with sukun or هْ means pausal -a(h)). Listen closely and report every place where the audio differs from the text in a way a learner would notice: a final or case vowel added, dropped or changed (-u/-a/-i/-un/-an/-in), ة read as -at where it should be -a(h) or vice versa, a glottal stop inserted on a hamzat al-waṣl that should be silent, a helping vowel missing, a doubled consonant (shadda) not doubled, a sun-letter assimilation missed, a wrong or garbled word, a missing/extra word, or an unnatural pause or run-on that blurs a word boundary. Ignore vowel length and stress, voice quality and speed.
Reply as JSON: [{"n": N, "word": "the Arabic word", "expected": "how it should sound (Latin)", "heard": "what you hear (Latin)", "kind": one of "final_vowel","ta_marbuta","wasl_glottal","helping_vowel","shadda","sun_letter","wrong_word","boundary","other"}]. Return [] if all clips match."""
async def judge(cl, batch):
    parts = [{"text": PROMPT}]
    for n, (exp, p) in batch:
        parts += [{"text": f"CLIP {n}: {exp}"}, {"inline_data": {"mime_type": "audio/mpeg", "data": base64.b64encode(open(p, "rb").read()).decode()}}]
    for attempt in range(3):
        try:
            r = await cl.post(f"https://generativelanguage.googleapis.com/v1beta/models/{a.model}:generateContent", params={"key": settings.gemini_key},
                          json={"contents": [{"parts": parts}], "generationConfig": {"temperature": 0, "responseMimeType": "application/json"}}, timeout=600)
        except httpx.HTTPError:
            await asyncio.sleep(5); continue
        if r.status_code == 200:
            try: return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
            except Exception: pass
        await asyncio.sleep(5)
    return [{"n": -1, "kind": "judge_error"}]
async def main():
    cases = []
    for it in items:
        for st in a.styles.split(","):
            exp, vt = fn(it, st)
            cases.append((it.id, st, exp, vt))
    async with httpx.AsyncClient() as cl0:
        paths = await asyncio.gather(*[clip(cl0, vt) for *_, vt in cases])
    numbered = [(i + 1, (c[2], p)) for i, (c, p) in enumerate(zip(cases, paths))]
    batches = [numbered[i:i + 15] for i in range(0, len(numbered), 15)]
    out = []
    async with httpx.AsyncClient() as cl:
        for rep in range(a.repeat):
            res = await asyncio.gather(*[judge(cl, b) for b in batches])
            out.append([f for r in res for f in r])
    from collections import Counter
    if any(f.get("kind") == "judge_error" for fs in out for f in fs):
        raise SystemExit("judge failed: no result")
    for rep, fs in enumerate(out):
        bad = {f["n"] for f in fs}
        print(f"{a.voice} {a.variant} run {rep}: {len(bad)}/{len(cases)} clips flagged; kinds {dict(Counter(f.get('kind') for f in fs))}")
    json.dump({"cases": cases, "findings": out}, open(a.out or f"{D}/result_{a.variant}_{a.rate}{a.tag}.json", "w"), ensure_ascii=False, indent=1)
asyncio.run(main())
