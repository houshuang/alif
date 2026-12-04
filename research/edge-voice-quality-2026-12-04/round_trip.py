"""Round-trip quality check of the free Edge voice: TTS -> audio LLM transcription with tashkeel -> compare."""
import asyncio, base64, json, os, random, re, sqlite3, sys, unicodedata
from pathlib import Path

import httpx
sys.path.insert(0, "/opt/alif/backend")
from app.services.tts import _edge_synthesize, FREE_VOICE
from app.config import settings

OUT = Path("/tmp/edge_quality"); OUT.mkdir(exist_ok=True)
MODELS = sys.argv[1].split(",") if len(sys.argv) > 1 else ["gemini-3-pro-preview", "gemini-3-flash-preview"]
HARAKAT = "ًٌٍَُِّْ"

PROMPT = (
    "You are a phonetic transcriber of Modern Standard Arabic. Transcribe this audio exactly as it is "
    "pronounced, with full tashkeel on every word: every short vowel, shadda, tanwin and the case ending "
    "exactly as spoken. If a final vowel is not pronounced, write sukun on the last letter. Do NOT correct "
    "grammar or write the expected form: if the speaker says a wrong vowel, write the wrong vowel. "
    "Output only the Arabic transcription, nothing else."
)

def strip_marks(w): return "".join(c for c in w if c not in HARAKAT and c != "ٰ")
def words(t):
    t = unicodedata.normalize("NFC", t)
    t = re.sub(r"[^؀-ۿ\s]", " ", t)
    t = re.sub(r"[،؛؟]", " ", t)
    return [w for w in t.split() if strip_marks(w)]
def marks_by_letter(w):
    out, cur = [], None
    for c in w:
        if c in HARAKAT:
            if cur is not None: out[-1][1] += c
        else:
            out.append([c, ""]); cur = c
    return [(l, "".join(sorted(m.replace("ْ", "")))) for l, m in out]  # ignore sukun differences

def compare(ref, hyp):
    """Word-aligned by consonant skeleton. Returns per-word results, skipping the sentence-final word's last vowel."""
    rw, hw = words(ref), words(hyp)
    res = []
    hs = [strip_marks(w) for w in hw]
    j = 0
    for i, w in enumerate(rw):
        sk = strip_marks(w)
        k = next((x for x in range(j, min(j + 3, len(hs))) if hs[x] == sk), None)
        if k is None:
            res.append({"ref": w, "hyp": None, "skeleton_ok": False}); continue
        j = k + 1
        rm, hm = marks_by_letter(w), marks_by_letter(hw[k])
        rm_t = [m for _, m in rm]; hm_t = [m for _, m in hm]
        internal_ok = rm_t[:-1] == hm_t[:-1]
        final_ok = rm_t[-1:] == hm_t[-1:]
        res.append({"ref": w, "hyp": hw[k], "skeleton_ok": True, "internal_ok": internal_ok,
                    "final_ok": final_ok, "is_last": i == len(rw) - 1})
    return res

def corrupt(text, rng):
    """Swap case endings on two non-final words (u<->a) and flip one internal fatha->kasra, to test whether the judge listens."""
    ws = text.split()
    idx = [i for i, w in enumerate(ws[:-1]) if re.search("[َُِ]$", strip_punct(w))]
    rng.shuffle(idx)
    changed = []
    for i in idx[:2]:
        w = ws[i]
        m = re.search("([َُِ])([^؀-ۿ]*)$", w)
        new = {"َ": "ُ", "ُ": "َ", "ِ": "َ"}[m.group(1)]
        ws[i] = w[: m.start(1)] + new + w[m.end(1):]
        changed.append(i)
    return " ".join(ws), changed
def strip_punct(w): return re.sub(r"[^؀-ۿ]", "", w)

MINIMAL = [
    ("كَتَبَ الْوَلَدُ الدَّرْسَ.", "form I active"),
    ("كُتِبَ الدَّرْسُ أَمْسِ.", "passive"),
    ("عَلِمَ الطَّالِبُ الْخَبَرَ.", "form I"),
    ("عَلَّمَ الْمُعَلِّمُ الطَّالِبَ.", "form II shadda"),
    ("أَكْتُبُ رِسَالَةً إِلَى أُمِّي.", "1sg form I a-"),
    ("أُكَلِّمُ صَدِيقِي كُلَّ يَوْمٍ.", "1sg form II u-"),
    ("أُرْسِلُ الرِّسَالَةَ غَدًا.", "1sg form IV u-"),
    ("ضَرَبَ الظَّالِمُ الضَّعِيفَ.", "emphatics ض ظ"),
]

async def tts(text, name):
    p = OUT / f"{name}.mp3"
    if not p.exists():
        p.write_bytes(await _edge_synthesize(text, FREE_VOICE))
    return p

async def transcribe(client, model, path):
    b64 = base64.b64encode(path.read_bytes()).decode()
    body = {"contents": [{"parts": [{"text": PROMPT}, {"inline_data": {"mime_type": "audio/mpeg", "data": b64}}]}],
            "generationConfig": {"temperature": 0}}
    r = await client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          params={"key": settings.gemini_key}, json=body, timeout=120)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

async def main():
    rng = random.Random(7)
    db = sqlite3.connect("file:/opt/alif/backend/data/alif.db?mode=ro", uri=True)
    rows = db.execute("select id, arabic_text from sentences where is_active=1 and source not in ('book','corpus') "
                      "and length(arabic_text) between 40 and 160 order by random() limit 400").fetchall()
    rows = [r for r in rows if sum(c in HARAKAT for c in r[1]) > len(r[1]) * 0.25][:20]
    items = [(f"s{sid}", t, "app sentence", None) for sid, t in rows]
    for sid, t in rows[:5]:
        ct, changed = corrupt(t, rng)
        items.append((f"s{sid}_wrong", ct, "control: wrong vowels spoken", t))
    items += [(f"min{i}", t, label, None) for i, (t, label) in enumerate(MINIMAL)]
    results = []
    async with httpx.AsyncClient() as client:
        for name, text, kind, original in items:
            path = await tts(text, name)
            rec = {"name": name, "kind": kind, "text": text, "original": original, "hyp": {}}
            for model in MODELS:
                try:
                    rec["hyp"][model] = await transcribe(client, model, path)
                except Exception as e:
                    rec["hyp"][model] = f"ERROR {e}"
            results.append(rec)
            print(name, "done", flush=True)
    (OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))

asyncio.run(main())
