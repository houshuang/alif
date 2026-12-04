"""Voice-quality harness: text variants -> Edge clips -> gemini-4-neon deviation report.
usage: harness.py VARIANT_NAME [--rate -30] [--repeat 1]
Variant = function(item, style) -> (expected_text, voice_text) defined in variants.py."""
import asyncio, base64, json, sys, os, hashlib, argparse
sys.path.insert(0, os.environ.get("ALIF_BACKEND", "/Users/stian/src/alif/backend")); sys.path.insert(0, os.path.dirname(__file__))
import httpx, edge_tts
from app.config import settings
from app.models import ListeningItem
import variants
ap = argparse.ArgumentParser(); ap.add_argument("variant"); ap.add_argument("--rate", default="-30"); ap.add_argument("--repeat", type=int, default=1)
ap.add_argument("--limit", type=int, default=60); ap.add_argument("--model", default="gemini-4-neon"); ap.add_argument("--items", default="items.json"); ap.add_argument("--tag", default=""); ap.add_argument("--styles", default="full,spoken")
a = ap.parse_args()
D = os.path.dirname(__file__); CL = f"{D}/clips"; os.makedirs(CL, exist_ok=True)
rows = json.load(open(os.path.join(D, a.items)))[: a.limit]
items = [ListeningItem(id=r["id"], arabic_text=r["arabic_text"], english_text=r["english_text"], words_json=json.loads(r["words_json"]), features_json={}, times_heard=0) for r in rows]
fn = getattr(variants, a.variant)
rate = f"{int(a.rate):+d}%"
async def clip(text):
    p = f"{CL}/{hashlib.sha256((rate+text).encode()).hexdigest()[:16]}.mp3"
    if not os.path.exists(p):
        data = b""
        for attempt in range(3):
            try:
                async for c in edge_tts.Communicate(text, "ar-SA-ZariyahNeural", rate=rate).stream():
                    if c["type"] == "audio": data += c["data"]
                break
            except Exception: await asyncio.sleep(2)
        open(p, "wb").write(data)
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
    paths = await asyncio.gather(*[clip(vt) for *_, vt in cases])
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
        print(f"run {rep}: {len(bad)}/{len(cases)} clips flagged; kinds {dict(Counter(f.get('kind') for f in fs))}")
    json.dump({"cases": cases, "findings": out}, open(f"{D}/result_{a.variant}_{a.rate}{a.tag}.json", "w"), ensure_ascii=False, indent=1)
asyncio.run(main())
