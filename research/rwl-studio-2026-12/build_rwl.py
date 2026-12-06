"""Build the Laptop Synced Reading-While-Listening (RWL) Studio.

Reusable for any Arabic book pages (e.g. snapped pages of Capuccino, Bienes historie,
or owned physical books). Uses free Microsoft Edge TTS with WordBoundary millisecond
timestamps for exact word-by-word highlighting across two voices (Zariyah + Hamed)
at $0.00 cost.

Run:
  backend/.venv/bin/python research/rwl-studio-2026-12/build_rwl.py
"""
import asyncio
import hashlib
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIO = HERE / "audio"
VOICES = {
    "zariyah": {"id": "ar-SA-ZariyahNeural", "label": "Zariyah (f.)"},
    "hamed": {"id": "ar-SA-HamedNeural", "label": "Hamed (m.)"},
}

# Pre-loaded with 2 real pages from the learner's own physical books (2026-12-06).
# Tomorrow, drop snapped pages of Capuccino or حين إختفى النحل into PAGES to rebuild in ~10s.
PAGES = [
    {
        "id": "ghafwa-p87",
        "title": "غفوةٌ ذاتَ ظهيرة — p. 87",
        "subtitle": "Abdulaziz Al-Saqabi · Contemporary Saudi novel · ~90% coverage · 14.8 w/sent",
        "sentences": [
            (
                "قرّرنا أن نلتقي حين تسمح الظروف، واستأذنتُ من والدي مسعود أن أستضيف أحمد بالبيت، وفعلاً جاء أكثر من مرة.",
                "We decided to meet whenever circumstances allowed, and I asked my father Masoud's permission to host Ahmad at home, and indeed he came more than once.",
                {"تسمح": "allow", "استأذنت": "asked permission", "أستضيف": "host"},
            ),
            (
                "كنت أعدّ الشاي والقهوة قبل أن يحضر. نجلس ونتحدث عن قراءاتنا.",
                "I would prepare tea and coffee before he arrived. We would sit and talk about our reading.",
                {"أعدّ": "prepare", "قراءاتنا": "our readings"},
            ),
            (
                "كان يتوقّع أن والدتي داخل البيت، وعلم بعد زمن أنه ليس في ذلك السكن سواي مع والدي مسعود، وعرف بعد زمن أن مسعود والدي بالتبنّي.",
                "He expected my mother to be inside the house, and learned after a while that no one lived in that residence except me and my father Masoud, and later learned that Masoud was my adoptive father.",
                {"يتوقع": "expect", "سواي": "other than me", "بالتبني": "by adoption"},
            ),
            (
                "لم يجفل من صحبة رجل أشبه بلقيط، بلا أصل معروف. بقيت علاقته طبيعية، بل ازدادت الألفة بيننا.",
                "He did not recoil from the company of a man like a foundling, with no known origin. His relationship remained natural; indeed, the closeness between us grew.",
                {"يجفل": "recoil / shy away", "صحبة": "company", "لقيط": "foundling", "الألفة": "closeness / intimacy"},
            ),
            (
                "علمت أنه خريج كلية المعلمين المتوسطة، وهو أستاذ في الصفوف الابتدائية الأولى، لم يتزوّج بعد، ووالده يخاف عليه من الفتنة.",
                "I learned he was a graduate of the intermediate teachers' college, teaching in the early primary grades, not yet married, and his father feared temptation for him.",
                {"خريج": "graduate", "الصفوف": "grades / classes", "الفتنة": "temptation / turmoil"},
            ),
            (
                "لذا، جاء سفره إلى القاهرة بعد إلحاح وتوسّط مني، وذلك بعد أن أخبره أحمد بقصتي وأنني عشت يتيماً.",
                "Therefore, his trip to Cairo came after insistence and mediation on my part, after Ahmad told him my story and that I had grown up an orphan.",
                {"إلحاح": "insistence", "توسط": "mediation", "يتيما": "orphan"},
            ),
            (
                "لذا، توخّى والد أحمد فيّ الخير، ورضي أن نسافر بعد أن تعهّدنا أن نلتزم الأخلاق الإسلامية.",
                "So Ahmad's father saw good in me, and agreed that we could travel after we pledged to uphold Islamic ethics.",
                {"توخى": "sought / saw", "رضي": "agreed / was pleased", "تعهدنا": "we pledged", "نلتزم": "adhere to"},
            ),
            (
                "أحمد مملوء بهموم كثيرة، إنسان مرهف الحس، كان يحلم أن يكون شاعراً مثل محمود درويش، وحلمه الآخر أن يذهب إلى بيروت.",
                "Ahmad was filled with many worries—a person of delicate sensibility—who dreamed of becoming a poet like Mahmoud Darwish, and his other dream was to go to Beirut.",
                {"مملوء": "filled", "هموم": "worries", "مرهف الحس": "sensitive / refined"},
            ),
            (
                "في هذه الأيام، كان الاجتياح الإسرائيلي، وكانت هنالك غصّة في الحلق. كان أحمد يقول: «أتعرف ماذا يعني فقد بيروت، يعني أن نفقد بوصلتنا الثقافية؟».",
                "In those days came the Israeli invasion, and there was a lump in the throat. Ahmad used to say: 'Do you know what losing Beirut means? It means losing our cultural compass.'",
                {"الاجتياح": "invasion", "غصة": "lump in the throat", "بوصلتنا": "our compass"},
            ),
            (
                "أعرف أن بقاءه في الطائف خاصة وهو يسمع أخبار الاجتياح يزيد اكتئابه.",
                "I know that staying in Taif—especially while hearing news of the invasion—deepened his depression.",
                {"بقاءه": "his staying", "اكتئابه": "his depression"},
            ),
            (
                "أما أنا، فكتلة من الاكتئاب، ولاسيما وأنا أرى والدي مسعود يذوي يوماً بعد يوم، ويفضّل البقاء أطول وقت في الحرم المكي الشريف بعيداً عني.",
                "As for me, I was a bundle of depression, especially watching my father Masoud wither day by day, preferring to spend as much time as possible in the Grand Mosque of Mecca, far from me.",
                {"كتلة": "lump / bundle", "لاسيما": "especially", "يذوي": "wither / fade"},
            ),
        ],
    },
    {
        "id": "kukla-p123",
        "title": "الدُّمية (Kukla) — p. 123",
        "subtitle": "Ahmet Ümit · Detective thriller · ~88% coverage · 15.5 w/sent",
        "sentences": [
            (
                "وفي تلك اللحظة انتبهت للباب الأيمن للسيارة. كان مزلاج القفل مرفوعاً، وهذا يعني أن الباب لم يكن مقفلاً، رغم أنني لم أفتح سوى مزلاج الباب الذي دخلت منه.",
                "At that moment I noticed the right door of the car. The lock latch was up, which meant the door wasn't locked, even though I had only opened the latch of the door I entered through.",
                {"انتبهت": "I noticed", "مزلاج": "latch / bolt", "مرفوعا": "raised / up", "مقفلا": "locked"},
            ),
            (
                "أيعقل أنني تركته مرفوعاً ليلة البارحة؟ لا، فهذا مستحيل. ومهما كنت ثملاً، من المحال أن أغادر السيارة ما لم أقفل جميع أبوابها.",
                "Could I possibly have left it up last night? No, that's impossible. No matter how drunk I was, it's impossible I'd leave the car without locking all its doors.",
                {"أيعقل": "is it conceivable", "البارحة": "last night", "ثملا": "drunk", "المحال": "impossible"},
            ),
            (
                "كما أنني البارحة حين ركنت السيارة، لم أكن قد احتسيت قطرة شراب واحدة، أجل ولكنني كنت عائداً من منزل فوندا، بعد أن تعرضت لصدمة كبيرة.",
                "Besides, yesterday when I parked the car I hadn't had a single drop to drink—yes, though I was returning from Funda's house after suffering a huge shock.",
                {"ركنت": "I parked", "احتسيت": "I drank / sipped", "صدمة": "shock"},
            ),
            (
                "أيعقل أنني نسيت الأمر تحت وطأة الصدمة التي مررت بها؟ ولم لا؟ فقد كنت منهاراً جرّاء الخيانة التي تعرضت لها، والتي أعمت بصيرتي وأحرقت روحي بنيران الغيرة الكاوية.",
                "Could I have forgotten under the weight of the shock I went through? Why not? I was shattered by the betrayal I had suffered, which blinded my insight and burned my soul with scorching jealousy.",
                {"وطأة": "weight / pressure", "منهارا": "collapsed / shattered", "جراء": "as a result of", "الغيرة الكاوية": "scorching jealousy"},
            ),
            (
                "وقد يكون ذلك سبب عدم انتباهي لمزلاج الباب، ولكن ذلك الباب لم يُستعمل منذ ما يقارب الأسبوع.",
                "That might explain why I didn't notice the door latch, yet that door hadn't been used for nearly a week.",
                {"يستعمل": "be used (passive)", "يقارب": "approaches / nearly"},
            ),
            (
                "حسناً فلأتذكّر، أعتقد أن آخر من ركب السيارة هو أوموت، ولكن متى؟ أظنه كان يوم الثلاثاء، لا لا، فقد اتفقنا على الثلاثاء، ولكنه أجّل الموعد للأربعاء بسبب انشغاله بما لا أعرف.",
                "Alright, let me remember—I think the last person who rode in the car was Umut, but when? I think it was Tuesday—no, no, we agreed on Tuesday, but he postponed it to Wednesday because he was busy with something I don't know.",
                {"فلأتذكر": "let me remember", "أجل": "postponed", "انشغاله": "his being busy"},
            ),
            (
                "فأنا أذكر ما حصل جيداً في ذلك الأربعاء، فقد كان يريد أن يشتري شيئاً ما لحاسوبه، ولأنني لم أكن أحمل ما يكفي من النقود، توجهنا إلى صراف البنك الآلي. ومنذ ذلك الحين لم يستعمل أحد هذا الباب.",
                "I remember what happened that Wednesday very well: he wanted to buy something for his computer, and since I wasn't carrying enough cash, we headed to the ATM. Since then, nobody used that door.",
                {"حاسوبه": "his computer", "توجهنا": "we headed", "صراف البنك الآلي": "ATM"},
            ),
            (
                "إذًا فما الذي حدث؟ الجواب واضح؛ فقد دخل أحدهم السيارة. أشعلت الضوء الداخلي على الفور، وبدأت البحث جزعاً.",
                "So what happened? The answer is obvious: someone got into the car. I switched on the interior light immediately and began searching anxiously.",
                {"على الفور": "immediately", "جزعا": "anxiously / in alarm"},
            ),
            (
                "فتحت تابلو السيارة بحثاً عن شيء مختفٍ، ولكن ما من شيء استرعى انتباهي، كما أنه لم يكن هناك ما يغري بالسرقة.",
                "I opened the glovebox looking for anything missing, but nothing caught my attention, and there was nothing worth stealing anyway.",
                {"تابلو": "glovebox / dashboard", "استرعى انتباهي": "caught my attention", "يغري": "tempt"},
            ),
            (
                "وكما في كل مرة بدأت الغيوم تنقشع في ذهني المتلبد في نهاية المطاف. فالأشخاص الذين دخلوا سيارتي لم يكونوا لصوصاً، بل ذاتهم...",
                "And as always, the clouds finally began to clear in my fogged mind. The people who entered my car were not thieves—they were the very same ones...",
                {"تنقشع": "clear / disperse", "المتلبد": "clouded / fogged", "نهاية المطاف": "in the end", "لصوصا": "thieves"},
            ),
        ],
    },
]

TASHKEEL_RE = re.compile(r"[\u064B-\u065F\u0670]")
PUNCT_STRIP = ".,،؛؟!«»\"'()[]…"


def strip_tashkeel(text: str) -> str:
    return TASHKEEL_RE.sub("", text)


def norm_tok(t: str) -> str:
    t = strip_tashkeel(t).strip(PUNCT_STRIP)
    return t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")


async def synth_with_boundaries(text: str, voice_id: str) -> tuple[str, list[dict], int]:
    """Generate MP3 + exact WordBoundary millisecond list, cached by text+voice."""
    key = hashlib.sha256(f"{voice_id}|+0%|{text}".encode()).hexdigest()[:16]
    mp3_path = AUDIO / f"{key}.mp3"
    wb_path = AUDIO / f"{key}.wb.json"

    if mp3_path.exists() and mp3_path.stat().st_size > 0 and wb_path.exists():
        meta = json.loads(wb_path.read_text(encoding="utf-8"))
        return f"audio/{key}.mp3", meta["boundaries"], meta["duration_ms"]

    comm = edge_tts.Communicate(text, voice_id, rate="+0%", boundary="WordBoundary")
    audio_buf = bytearray()
    boundaries = []
    max_end = 0
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio_buf.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            start_ms = round(chunk["offset"] / 10000)
            dur_ms = round(chunk["duration"] / 10000)
            end_ms = start_ms + dur_ms
            if end_ms > max_end:
                max_end = end_ms
            boundaries.append({"t": chunk["text"], "s": start_ms, "e": end_ms})

    mp3_path.write_bytes(bytes(audio_buf))
    wb_path.write_text(json.dumps({"boundaries": boundaries, "duration_ms": max_end}, ensure_ascii=False), encoding="utf-8")
    return f"audio/{key}.mp3", boundaries, max_end


def align_tokens(tokens: list[dict], boundaries: list[dict]) -> list[dict]:
    """Monotonic lookahead alignment from display tokens to Edge WordBoundary events."""
    bi = 0
    n_b = len(boundaries)
    out = []
    for tok in tokens:
        nt = norm_tok(tok["text"])
        matched = None
        for look in range(bi, min(bi + 5, n_b)):
            nb = norm_tok(boundaries[look]["t"])
            if nb and nt and (nb == nt or nb in nt or nt in nb):
                matched = boundaries[look]
                bi = look + 1
                break
        if matched:
            out.append({**tok, "s": matched["s"], "e": matched["e"]})
        elif bi < n_b:
            # Fallback: consume next boundary monotonically so timing never stalls
            b = boundaries[bi]
            bi += 1
            out.append({**tok, "s": b["s"], "e": b["e"]})
        else:
            prev_e = out[-1]["e"] if out else 0
            out.append({**tok, "s": prev_e, "e": prev_e + 200})
    return out


async def build() -> None:
    import edge_tts as _et  # noqa: F401
    global edge_tts
    edge_tts = _et

    AUDIO.mkdir(exist_ok=True)
    payload_pages = []

    for page in PAGES:
        # Build flat token list with sentence index
        tokens = []
        sents_out = []
        for s_idx, (ar, en, glosses) in enumerate(page["sentences"]):
            words = ar.split()
            start_tok = len(tokens)
            for w in words:
                tokens.append({
                    "text": w,
                    "bare": strip_tashkeel(w),
                    "si": s_idx,
                })
            sents_out.append({
                "en": en,
                "glosses": glosses,
                "start_tok": start_tok,
                "end_tok": len(tokens) - 1,
            })

        full_text = " ".join(ar for ar, _, _ in page["sentences"])
        voices_out = {}
        for vkey, vinfo in VOICES.items():
            src, boundaries, dur_ms = await synth_with_boundaries(full_text, vinfo["id"])
            aligned = align_tokens(tokens, boundaries)
            # Compute sentence start/end ms from aligned tokens
            sent_times = []
            for s in sents_out:
                st = aligned[s["start_tok"]]["s"]
                en_t = aligned[s["end_tok"]]["e"]
                sent_times.append([st, en_t])
            wpm = round(len(tokens) / (dur_ms / 60000.0)) if dur_ms > 0 else 100
            voices_out[vkey] = {
                "label": vinfo["label"],
                "src": src,
                "duration_ms": dur_ms,
                "wpm_1x": wpm,
                "times": [[t["s"], t["e"]] for t in aligned],
                "sent_times": sent_times,
            }
            print(f"{page['id']} [{vkey}]: {len(tokens)} tokens, {len(boundaries)} WBs, {dur_ms/1000:.1f}s (~{wpm} wpm)")

        payload_pages.append({
            "id": page["id"],
            "title": page["title"],
            "subtitle": page["subtitle"],
            "word_count": len(tokens),
            "tokens": [{"t": t["text"], "b": t["bare"], "si": t["si"]} for t in tokens],
            "sentences": sents_out,
            "voices": voices_out,
        })

    app_json = json.dumps({"pages": payload_pages}, ensure_ascii=False).replace("</", "<\\/")
    (HERE / "index.html").write_text(PAGE_HTML.format(app_json=app_json), encoding="utf-8")
    print(f"wrote {HERE / 'index.html'}")


PAGE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Alif RWL Studio — Synced Reading-While-Listening</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Scheherazade+New:wght@400;700&display=swap" rel="stylesheet">
<style>
  :root {{
    --bg:#12121f; --surface:#1a1a2e; --surface2:#23233d; --border:#2d2d4a;
    --text:#eae7df; --dim:#9a98a4; --gold:#d4a056; --gold-bg:rgba(212,160,86,0.22);
    --green:#4caf7d; --green-bg:rgba(76,175,125,0.16);
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font:16px/1.55 -apple-system, system-ui, sans-serif; }}
  main {{ max-width:900px; margin:0 auto; padding:16px 16px 110px; }}
  .topbar {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px; }}
  .back {{ color:var(--gold); text-decoration:none; font-size:14px; border:1px solid var(--border); padding:5px 11px; border-radius:10px; background:var(--surface); }}
  h1 {{ font-size:22px; margin:0; }}
  .sub {{ color:var(--dim); font-size:13px; margin:4px 0 14px; }}

  .bar {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:12px; }}
  .pill {{ background:var(--surface); color:var(--dim); border:1px solid var(--border); border-radius:20px; min-height:36px; padding:0 13px; font-size:13px; cursor:pointer; }}
  .pill.active {{ background:var(--gold-bg); border-color:var(--gold); color:var(--gold); font-weight:600; }}
  button.ctrl {{ background:var(--surface); color:var(--text); border:1px solid var(--border); border-radius:10px; min-height:42px; padding:0 14px; font-size:14px; cursor:pointer; }}
  button.ctrl.primary {{ background:var(--gold-bg); border-color:var(--gold); color:var(--gold); font-weight:600; }}
  button.ctrl.active {{ border-color:var(--green); color:var(--green); background:var(--green-bg); }}

  /* Sticky player dock */
  .dock {{ position:sticky; top:0; z-index:20; background:rgba(18,18,31,0.96); backdrop-filter:blur(8px); border-bottom:1px solid var(--border); padding:10px 0 12px; margin-bottom:14px; }}
  .wpm-badge {{ margin-left:auto; font-family:ui-monospace, Menlo, monospace; font-size:13px; color:var(--gold); background:var(--surface); border:1px solid var(--border); padding:6px 10px; border-radius:10px; }}

  /* Page surface */
  .book-card {{ background:var(--surface); border:1px solid var(--border); border-radius:16px; padding:22px 24px; }}
  .arabic-flow {{ font-family:'Scheherazade New', serif; font-size:32px; line-height:2.05; direction:rtl; text-align:right; }}
  .tok {{ display:inline; padding:2px 3px; border-radius:6px; cursor:pointer; transition:background 0.06s; }}
  .tok:hover {{ background:rgba(255,255,255,0.07); }}
  .tok.sent-active {{ background:rgba(212,160,86,0.09); }}
  .tok.now {{ background:var(--gold); color:#12121f; font-weight:700; }}

  /* Translation / gloss drawer */
  .helper {{ margin-top:14px; background:var(--surface2); border:1px solid var(--border); border-left:3px solid var(--gold); border-radius:12px; padding:12px 14px; }}
  .helper-en {{ font-size:15px; color:var(--text); }}
  .gloss-row {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:8px; }}
  .gloss-chip {{ background:var(--surface); border:1px solid var(--border); border-radius:8px; padding:3px 9px; font-size:13px; }}
  .gloss-chip .ga {{ font-family:'Scheherazade New', serif; font-size:20px; color:var(--gold); margin-left:4px; }}

  /* Silent WPM benchmark bar */
  .bench {{ margin-top:14px; background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:12px 14px; display:flex; flex-wrap:wrap; align-items:center; gap:10px; font-size:14px; }}
  .bench-res {{ color:var(--green); font-family:ui-monospace, Menlo, monospace; font-weight:600; }}
  .hint {{ color:var(--dim); font-size:13px; margin-top:10px; }}
</style>
</head>
<body>
<main>
  <div class="topbar">
    <h1>Synced Reading-While-Listening (RWL)</h1>
    <a class="back" href="../">← Phonology Guide &amp; Drills</a>
  </div>
  <p class="sub" id="page-sub"></p>

  <div class="bar" id="page-picker"></div>

  <div class="dock">
    <div class="bar" style="margin-bottom:8px;">
      <button class="ctrl primary" id="play-btn">▶ Play</button>
      <button class="ctrl" id="loop-btn">Loop sentence: OFF</button>
      <button class="ctrl" id="en-btn">Translation: OFF</button>
      <button class="ctrl" id="mark-btn">Book marks: ON</button>
      <span class="wpm-badge" id="wpm-badge"></span>
    </div>
    <div class="bar" style="margin-bottom:0;">
      <span style="font-size:13px;color:var(--dim);">Speed:</span>
      <div id="speed-group" style="display:flex;gap:6px;flex-wrap:wrap;">
        <button class="pill" data-rate="0.7">0.70×</button>
        <button class="pill active" data-rate="0.85">0.85×</button>
        <button class="pill" data-rate="1">1.00×</button>
        <button class="pill" data-rate="1.15">1.15×</button>
      </div>
      <span style="font-size:13px;color:var(--dim);margin-left:8px;">Voice:</span>
      <div id="voice-group" style="display:flex;gap:6px;"></div>
    </div>
  </div>

  <div class="book-card">
    <div class="arabic-flow" lang="ar" dir="rtl" id="flow"></div>
    <div class="helper" id="helper" style="display:none;"></div>
  </div>

  <div class="bench">
    <button class="ctrl" id="bench-btn">⏱ Time silent read</button>
    <span id="bench-status" style="color:var(--dim);">Measure silent WPM before &amp; after RWL (click Start, read the page silently, click Done).</span>
    <span class="bench-res" id="bench-res"></span>
  </div>

  <p class="hint">Tip: Click any word to jump audio there &amp; inspect its sentence translation/glosses. Recommended 3-pass rhythm: (1) decode with Translation ON → (2) hide Translation, play at 0.85× then 1.00× with zero pausing → (3) loop 1 tricky sentence and shadow aloud for 60s.</p>
</main>
<audio id="audio"></audio>
<script>
const APP = {app_json};
const audio = document.getElementById('audio');
let state = {{
  pageIdx: 0,
  voice: 'zariyah',
  rate: 0.85,
  showMarks: true, // keep book's own light shaddas/tanwin vs fully stripped
  showEn: false,
  loopSent: false,
  activeSent: 0,
  activeTok: -1,
  raf: null,
  benchStart: null,
  benchLog: [],
}};

function curPage() {{ return APP.pages[state.pageIdx]; }}
function curVoice() {{ return curPage().voices[state.voice]; }}

function esc(s) {{
  return String(s).replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}

function renderPickers() {{
  const pp = document.getElementById('page-picker');
  pp.innerHTML = '';
  APP.pages.forEach((p, i) => {{
    const b = document.createElement('button');
    b.className = 'pill' + (i === state.pageIdx ? ' active' : '');
    b.textContent = p.title;
    b.addEventListener('click', () => {{
      audio.pause();
      state.pageIdx = i;
      state.activeSent = 0;
      state.activeTok = -1;
      loadPage();
    }});
    pp.appendChild(b);
  }});

  const vg = document.getElementById('voice-group');
  vg.innerHTML = '';
  Object.entries(curPage().voices).forEach(([k, v]) => {{
    const b = document.createElement('button');
    b.className = 'pill' + (k === state.voice ? ' active' : '');
    b.textContent = v.label;
    b.addEventListener('click', () => {{
      const wasPlaying = !audio.paused;
      const frac = audio.duration ? audio.currentTime / audio.duration : 0;
      state.voice = k;
      renderPickers();
      loadAudio(frac, wasPlaying);
    }});
    vg.appendChild(b);
  }});
}}

function updateWpmBadge() {{
  const eff = Math.round(curVoice().wpm_1x * state.rate);
  document.getElementById('wpm-badge').textContent = `Audio pace: ~${{eff}} wpm`;
}}

function loadAudio(frac = 0, autoplay = false) {{
  audio.src = curVoice().src;
  audio.playbackRate = state.rate;
  audio.preservesPitch = true;
  updateWpmBadge();
  if (frac > 0) {{
    audio.addEventListener('loadedmetadata', () => {{
      audio.currentTime = frac * audio.duration;
      if (autoplay) audio.play().catch(() => {{}});
    }}, {{ once: true }});
  }} else if (autoplay) {{
    audio.play().catch(() => {{}});
  }}
}}

function renderFlow() {{
  const p = curPage();
  const flow = document.getElementById('flow');
  flow.innerHTML = p.tokens.map((tok, i) =>
    `<span class="tok" data-i="${{i}}" data-si="${{tok.si}}">${{esc(state.showMarks ? tok.t : tok.b)}}</span>`
  ).join(' ');
  flow.querySelectorAll('.tok').forEach(el => el.addEventListener('click', () => {{
    const i = Number(el.dataset.i);
    const si = Number(el.dataset.si);
    state.activeSent = si;
    highlightTok(i, si);
    renderHelper();
    const tMs = curVoice().times[i][0];
    audio.currentTime = Math.max(0, tMs / 1000);
    audio.playbackRate = state.rate;
    audio.play().catch(() => {{}});
  }}));
}}

function renderHelper() {{
  const box = document.getElementById('helper');
  if (!state.showEn) {{
    box.style.display = 'none';
    return;
  }}
  const s = curPage().sentences[state.activeSent];
  const chips = Object.entries(s.glosses || {{}}).map(([ar, gl]) =>
    `<span class="gloss-chip"><span class="ga" lang="ar" dir="rtl">${{esc(ar)}}</span> = ${{esc(gl)}}</span>`
  ).join('');
  box.style.display = 'block';
  box.innerHTML = `<div class="helper-en">${{esc(s.en)}}</div>${{chips ? '<div class="gloss-row">' + chips + '</div>' : ''}}`;
}}

function highlightTok(tokIdx, sentIdx) {{
  if (tokIdx === state.activeTok && sentIdx === state.activeSent) return;
  const flow = document.getElementById('flow');
  flow.querySelectorAll('.tok.now').forEach(e => e.classList.remove('now'));
  if (sentIdx !== state.activeSent) {{
    flow.querySelectorAll('.tok.sent-active').forEach(e => e.classList.remove('sent-active'));
    if (sentIdx >= 0) {{
      flow.querySelectorAll(`.tok[data-si="${{sentIdx}}"]`).forEach(e => e.classList.add('sent-active'));
    }}
    state.activeSent = sentIdx;
    renderHelper();
  }}
  state.activeTok = tokIdx;
  if (tokIdx >= 0) {{
    const el = flow.querySelector(`.tok[data-i="${{tokIdx}}"]`);
    if (el) el.classList.add('now');
  }}
}}

function tick() {{
  if (!audio.paused) {{
    const ms = audio.currentTime * 1000;
    const v = curVoice();
    if (state.loopSent && state.activeSent >= 0) {{
      const [ss, se] = v.sent_times[state.activeSent];
      if (ms > se + 180) {{
        audio.currentTime = Math.max(0, ss / 1000);
      }}
    }}
    // Binary/linear search current token
    const times = v.times;
    let found = -1;
    for (let i = 0; i < times.length; i++) {{
      if (ms >= times[i][0] - 40 && ms <= times[i][1] + 90) {{
        found = i;
        break;
      }}
      if (times[i][0] > ms) {{
        found = Math.max(0, i - 1);
        break;
      }}
    }}
    if (found >= 0) {{
      highlightTok(found, curPage().tokens[found].si);
    }}
    state.raf = requestAnimationFrame(tick);
  }}
}}

function loadPage() {{
  document.getElementById('page-sub').textContent = curPage().subtitle + ` · ${{curPage().word_count}} words`;
  renderPickers();
  renderFlow();
  renderHelper();
  loadAudio(0, false);
  document.getElementById('play-btn').textContent = '▶ Play';
}}

document.getElementById('play-btn').addEventListener('click', () => {{
  if (audio.paused) {{
    audio.playbackRate = state.rate;
    audio.play().catch(() => {{}});
  }} else {{
    audio.pause();
  }}
}});
audio.addEventListener('play', () => {{
  document.getElementById('play-btn').textContent = '⏸ Pause';
  state.raf = requestAnimationFrame(tick);
}});
audio.addEventListener('pause', () => {{
  document.getElementById('play-btn').textContent = '▶ Play';
  if (state.raf) cancelAnimationFrame(state.raf);
}});
audio.addEventListener('ended', () => {{
  document.getElementById('play-btn').textContent = '▶ Play';
  highlightTok(-1, state.activeSent);
}});

document.querySelectorAll('#speed-group .pill').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('#speed-group .pill').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  state.rate = Number(b.dataset.rate);
  audio.playbackRate = state.rate;
  updateWpmBadge();
}}));

document.getElementById('loop-btn').addEventListener('click', e => {{
  state.loopSent = !state.loopSent;
  e.target.textContent = state.loopSent ? 'Loop sentence: ON' : 'Loop sentence: OFF';
  e.target.classList.toggle('active', state.loopSent);
}});

document.getElementById('en-btn').addEventListener('click', e => {{
  state.showEn = !state.showEn;
  e.target.textContent = state.showEn ? 'Translation: ON' : 'Translation: OFF';
  e.target.classList.toggle('active', state.showEn);
  renderHelper();
}});

document.getElementById('mark-btn').addEventListener('click', e => {{
  state.showMarks = !state.showMarks;
  e.target.textContent = state.showMarks ? 'Book marks: ON' : 'Book marks: OFF (bare)';
  renderFlow();
}});

// Silent WPM benchmark
document.getElementById('bench-btn').addEventListener('click', e => {{
  const status = document.getElementById('bench-status');
  const res = document.getElementById('bench-res');
  if (!state.benchStart) {{
    audio.pause();
    state.benchStart = performance.now();
    e.target.textContent = '⏹ Done reading';
    e.target.classList.add('primary');
    status.textContent = 'Reading silently… click Done when you reach the end of the page.';
  }} else {{
    const sec = (performance.now() - state.benchStart) / 1000;
    state.benchStart = null;
    e.target.textContent = '⏱ Time silent read';
    e.target.classList.remove('primary');
    const wpm = Math.round(curPage().word_count / (sec / 60));
    state.benchLog.push(`${{wpm}} wpm (${{sec.toFixed(0)}}s)`);
    status.textContent = 'Runs:';
    res.textContent = state.benchLog.join(' → ');
  }}
}});

loadPage();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    asyncio.run(build())
