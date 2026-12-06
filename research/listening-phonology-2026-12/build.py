"""Build the listening phonology & forced-parsing site: audio clips + index.html.

Run from the repo root with the backend venv (needs edge-tts):
  backend/.venv/bin/python research/listening-phonology-2026-12/build.py
Audio is cached in audio/ by text and rate; rerunning only makes missing clips.
Original 7 sections keep their validated voice_text(); new sections, drills,
clause passages, and fast-eyes chunks use app.services.arabic_voice.for_voice().
"""
import asyncio
import hashlib
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "backend"))

import edge_tts  # noqa: E402
from app.services.arabic_voice import for_voice  # noqa: E402

from content import SECTIONS, TITLE  # noqa: E402
from drills_content import CLAUSES, DRILL_CATEGORIES, DRILLS, FAST_EYES  # noqa: E402

VOICE = "ar-SA-ZariyahNeural"
RATES = {"slow": "-30%", "normal": "+0%"}
AUDIO = HERE / "audio"

FINAL_MARKS = "\u064c\u064d\u064e\u064f\u0650"  # -un -in -a -u -i (not -an \u064b)
TASHKEEL_RE = re.compile(r"[\u064B-\u065F\u0670]")


def strip_tashkeel(text: str) -> str:
    return TASHKEEL_RE.sub("", text)


def pausal(text: str) -> str:
    """Original pausal respelling for the 7 already-validated phonology sections."""
    words = text.split()
    last = words[-1]
    tail = ""
    while last and not ("\u0621" <= last[-1] <= "\u0652"):
        tail, last = last[-1] + tail, last[:-1]
    shadda = last.endswith("\u0651")
    if shadda:
        last = last[:-1]
    marks = FINAL_MARKS + ("\u064b" if last[-2:-1] == "ة" else "")
    if last and last[-1] in marks:
        last = last[:-1] + ("" if shadda or last[-2] == "\u0651" else "\u0652")
    if last.rstrip("\u0652").endswith("ة"):
        last = last.rstrip("\u0652")[:-1] + "هْ"
    if shadda:
        last += "\u0651\u0652"
    words[-1] = last + tail
    return " ".join(words)


def voice_text(text: str) -> str:
    return pausal(text).replace("\u064b\u0651ا", "\u0651ا\u064b").replace("\u064bا", "ا\u064b")


def all_examples(rule: dict) -> list:
    return list(rule["examples"]) + [e for group in rule.get("pairs", []) for e in group]


def clip_name(text: str, rate: str) -> str:
    return hashlib.sha256(f"{VOICE}|{rate}|{text}".encode()).hexdigest()[:16] + ".mp3"


async def make_clip(text: str, rate: str, sem: asyncio.Semaphore) -> str:
    name = clip_name(text, rate)
    path = AUDIO / name
    if not path.exists() or path.stat().st_size == 0:
        async with sem:
            if not path.exists() or path.stat().st_size == 0:
                for attempt in range(3):
                    try:
                        data = b""
                        async for chunk in edge_tts.Communicate(text, VOICE, rate=rate).stream():
                            if chunk["type"] == "audio":
                                data += chunk["data"]
                        if data:
                            path.write_bytes(data)
                            break
                    except Exception:
                        if attempt == 2:
                            raise
                        await asyncio.sleep(0.8 * (attempt + 1))
    return f"audio/{name}"


async def build() -> None:
    AUDIO.mkdir(exist_ok=True)
    sem = asyncio.Semaphore(5)

    # Pre-collect all (text, rate) jobs and generate missing clips concurrently
    jobs: set[tuple[str, str]] = set()
    for section in SECTIONS:
        for rule in section["rules"]:
            for arabic, _heard, _english, *extra in all_examples(rule):
                opts = extra[0] if extra else {}
                tts_input = opts.get("voice") or (for_voice(arabic) if opts.get("for_voice") else voice_text(arabic))
                for rate in RATES.values():
                    jobs.add((tts_input, rate))
                if "spoken" in opts:
                    jobs.add((opts["spoken"][0], RATES["slow"]))
    for item in DRILLS:
        tts = item.get("voice") or for_voice(item["ar"])
        for rate in RATES.values():
            jobs.add((tts, rate))
    for item in CLAUSES:
        tts = for_voice(" ".join(c["ar"] for c in item["clauses"]))
        for rate in RATES.values():
            jobs.add((tts, rate))
    for _chunk_ar, _gloss, ex_ar in FAST_EYES:
        tts = for_voice(ex_ar)
        for rate in RATES.values():
            jobs.add((tts, rate))

    missing_jobs = [(t, r) for (t, r) in sorted(jobs) if not (AUDIO / clip_name(t, r)).exists() or (AUDIO / clip_name(t, r)).stat().st_size == 0]
    if missing_jobs:
        print(f"Generating {len(missing_jobs)} missing clips...", flush=True)
        await asyncio.gather(*(make_clip(t, r, sem) for t, r in missing_jobs))

    # 1. Reference guide sections
    parts = []
    for section in SECTIONS:
        rules_html = []
        for rule in section["rules"]:
            async def card(arabic, heard, english, *extra, label=""):
                buttons = []
                opts = extra[0] if extra else {}
                tts_input = opts.get("voice") or (for_voice(arabic) if opts.get("for_voice") else voice_text(arabic))
                srcs = {}
                for name, rate in RATES.items():
                    srcs[name] = await make_clip(tts_input, rate, sem)
                    buttons.append(f'<button data-src="{srcs[name]}">{name}</button>')
                spoken_line = ""
                if "spoken" in opts:
                    tts, spoken_heard = opts["spoken"]
                    src = await make_clip(tts, RATES["slow"], sem)
                    buttons.append(f'<button data-src="{src}">no endings</button>')
                    spoken_line = f'<div class="heard">no endings: {html.escape(spoken_heard)}</div>'
                tag = f'<span class="pair-tag">{label}</span>' if label else ""
                return srcs, (
                    f'<div class="ex">{tag}<div class="ar" lang="ar" dir="rtl">{html.escape(arabic)}</div>'
                    f'<div class="heard">{html.escape(heard)}</div>{spoken_line}'
                    f'<div class="en">{html.escape(english)}</div>'
                    f'<div class="btns">{"".join(buttons)}</div></div>'
                )

            examples_html = []
            for example in rule["examples"]:
                examples_html.append((await card(*example))[1])
            for group in rule.get("pairs", []):
                cards, seqs = [], {name: [] for name in RATES}
                for i, example in enumerate(group):
                    srcs, card_html = await card(*example, label="ABC"[i])
                    cards.append(card_html)
                    for name in RATES:
                        seqs[name].append(srcs[name])
                if len(group) > 1:
                    compare = "".join(
                        f'<button class="primary" data-seq="{"|".join(seqs[name])}">compare {name}</button>'
                        for name in RATES
                    )
                    examples_html.append(f'<div class="pair">{"".join(cards)}<div class="btns">{compare}</div></div>')
                else:
                    examples_html.append("".join(cards))
            rules_html.append(f'<div class="rule"><p>{html.escape(rule["rule"])}</p>{"".join(examples_html)}</div>')
        parts.append(f'<section id="{section["id"]}"><h2>{html.escape(section["title"])}</h2>{"".join(rules_html)}</section>')

    # 2. Interactive Forced-Parsing Drills
    drill_payload = []
    for item in DRILLS:
        tts = item.get("voice") or for_voice(item["ar"])
        slow_src = await make_clip(tts, RATES["slow"], sem)
        norm_src = await make_clip(tts, RATES["normal"], sem)
        drill_payload.append({
            "id": item["id"],
            "cat": item["cat"],
            "modes": item["modes"],
            "ar": item["ar"],
            "bare": strip_tashkeel(item["ar"]),
            "heard": item["heard"],
            "options": item["options"],
            "ans": item["ans"],
            "cue": item["cue"],
            "slow": slow_src,
            "normal": norm_src,
        })

    # 3. Progressive Clause Unfolding
    clause_payload = []
    for item in CLAUSES:
        full_ar = " ".join(c["ar"] for c in item["clauses"])
        tts = for_voice(full_ar)
        slow_src = await make_clip(tts, RATES["slow"], sem)
        norm_src = await make_clip(tts, RATES["normal"], sem)
        clause_payload.append({
            "id": item["id"],
            "title": item["title"],
            "word_count": len(full_ar.split()),
            "slow": slow_src,
            "normal": norm_src,
            "clauses": [
                {
                    "ar": c["ar"],
                    "bare": strip_tashkeel(c["ar"]),
                    "role": c["role"],
                    "gloss": c["gloss"],
                    "note": c["note"],
                }
                for c in item["clauses"]
            ],
        })

    # 4. Fast-Eyes Unvocalized Chunk Flush
    fast_payload = []
    for chunk_ar, gloss, ex_ar in FAST_EYES:
        tts = for_voice(ex_ar)
        norm_src = await make_clip(tts, RATES["normal"], sem)
        slow_src = await make_clip(tts, RATES["slow"], sem)
        fast_payload.append({
            "ar": chunk_ar,
            "bare": strip_tashkeel(chunk_ar),
            "gloss": gloss,
            "ex_ar": ex_ar,
            "ex_bare": strip_tashkeel(ex_ar),
            "normal": norm_src,
            "slow": slow_src,
        })

    nav = "".join(f'<a href="#{s["id"]}">{html.escape(s["title"])}</a>' for s in SECTIONS)
    app_data = json.dumps(
        {
            "categories": DRILL_CATEGORIES,
            "drills": drill_payload,
            "clauses": clause_payload,
            "fast": fast_payload,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")

    (HERE / "index.html").write_text(
        PAGE.format(
            title=html.escape(TITLE),
            nav=nav,
            body="".join(parts),
            app_data=app_data,
        ),
        encoding="utf-8",
    )
    print(
        f"wrote {HERE / 'index.html'}; {len(list(AUDIO.glob('*.mp3')))} clips "
        f"({len(SECTIONS)} sections, {len(drill_payload)} drills, "
        f"{len(clause_payload)} clause passages, {len(fast_payload)} fast-eyes chunks)"
    )


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — Guide & Drills</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Scheherazade+New:wght@400;700&display=swap" rel="stylesheet">
<style>
  :root {{
    --bg:#12121f; --surface:#1a1a2e; --surface2:#22223a; --border:#2a2a45;
    --text:#e8e6e0; --dim:#9a98a0; --gold:#d4a056; --gold-dim:rgba(212,160,86,0.16);
    --green:#4caf7d; --green-bg:rgba(76,175,125,0.15);
    --red:#e06c75; --red-bg:rgba(224,108,117,0.15);
    --blue:#6fa8dc;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font:16px/1.55 -apple-system, system-ui, sans-serif; }}
  main {{ max-width:740px; margin:0 auto; padding:16px 16px 88px; }}
  h1 {{ font-size:23px; margin:6px 0 4px; }}
  .subtitle {{ color:var(--dim); font-size:14px; margin:0 0 16px; }}

  /* Top mode tabs */
  .tabs {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:6px; margin-bottom:20px; position:sticky; top:0; z-index:20; background:var(--bg); padding:8px 0 10px; border-bottom:1px solid var(--border); }}
  .tab {{ background:var(--surface); color:var(--dim); border:1px solid var(--border); border-radius:12px; min-height:44px; padding:8px 4px; font-size:13px; font-weight:600; cursor:pointer; text-align:center; text-decoration:none; display:flex; align-items:center; justify-content:center; }}
  .tab.active {{ background:var(--gold-dim); border-color:var(--gold); color:var(--gold); }}
  .panel {{ display:none; }}
  .panel.active {{ display:block; }}

  /* Guide styles */
  nav.toc {{ display:flex; flex-wrap:wrap; gap:7px; margin-bottom:20px; }}
  nav.toc a {{ color:var(--gold); text-decoration:none; font-size:13px; border:1px solid var(--border); border-radius:12px; padding:4px 10px; background:var(--surface); }}
  h2 {{ font-size:19px; color:var(--gold); margin:30px 0 8px; }}
  .rule p {{ margin:12px 0 10px; }}
  .pair {{ border-left:3px solid var(--gold); padding:4px 0 10px 10px; margin:14px 0; }}
  .pair-tag {{ float:left; color:var(--gold); font-weight:700; font-size:14px; }}
  .ex {{ background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:12px 14px; margin:8px 0; }}
  .ar {{ font-family:'Scheherazade New', serif; font-size:30px; line-height:1.75; text-align:right; padding-top:4px; }}
  .ar.big {{ font-size:36px; text-align:center; }}
  .heard {{ font-family:ui-monospace, Menlo, monospace; color:var(--gold); font-size:14px; margin-top:2px; }}
  .en {{ color:var(--dim); font-size:14px; margin-top:3px; }}
  .btns {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }}
  button {{ background:transparent; color:var(--text); border:1px solid var(--border); border-radius:10px; min-height:42px; padding:0 14px; font-size:14px; cursor:pointer; }}
  button:active {{ transform:scale(0.98); }}
  button.playing {{ border-color:var(--gold); color:var(--gold); }}
  button.primary {{ background:var(--gold-dim); border-color:var(--gold); color:var(--gold); font-weight:600; }}
  button.good {{ background:var(--green-bg); border-color:var(--green); color:var(--green); font-weight:600; }}
  button.warn {{ background:var(--red-bg); border-color:var(--red); color:var(--red); font-weight:600; }}

  /* Controls bar */
  .controls {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:14px; }}
  .pill-group {{ display:flex; gap:6px; flex-wrap:wrap; }}
  .pill {{ background:var(--surface); color:var(--dim); border:1px solid var(--border); border-radius:20px; min-height:36px; padding:0 12px; font-size:13px; }}
  .pill.active {{ background:var(--gold-dim); border-color:var(--gold); color:var(--gold); font-weight:600; }}
  .stat-bar {{ display:flex; justify-content:space-between; align-items:center; font-size:13px; color:var(--dim); margin-bottom:10px; }}

  /* Drill card */
  .card {{ background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:16px; margin-bottom:14px; }}
  .prompt-box {{ min-height:84px; display:flex; flex-direction:column; justify-content:center; align-items:center; padding:12px 6px; border-bottom:1px solid var(--border); margin-bottom:14px; }}
  .ear-hint {{ color:var(--dim); font-size:14px; margin-top:8px; text-align:center; }}
  .opt-list {{ display:flex; flex-direction:column; gap:8px; }}
  .opt {{ width:100%; text-align:left; padding:11px 14px; min-height:46px; background:var(--surface2); border:1px solid var(--border); border-radius:11px; color:var(--text); font-size:15px; line-height:1.35; }}
  .opt.correct {{ background:var(--green-bg); border-color:var(--green); color:#d8f5e5; }}
  .opt.wrong {{ background:var(--red-bg); border-color:var(--red); color:#fbd5d8; }}
  .opt:disabled {{ cursor:default; }}
  .feedback {{ margin-top:14px; padding:12px 14px; border-radius:11px; background:var(--surface2); border-left:3px solid var(--gold); }}
  .feedback.ok {{ border-left-color:var(--green); }}
  .feedback.bad {{ border-left-color:var(--red); }}
  .cue {{ font-size:14px; color:var(--text); margin-top:6px; }}
  .badge {{ display:inline-block; font-size:12px; padding:2px 8px; border-radius:8px; background:var(--gold-dim); color:var(--gold); font-weight:600; margin-bottom:6px; }}

  /* Clause unfolding */
  .clause-item {{ padding:10px 12px; margin:8px 0; border-radius:10px; background:var(--surface2); border-left:3px solid var(--gold); }}
  .clause-role {{ font-size:12px; font-weight:600; color:var(--gold); text-transform:uppercase; letter-spacing:0.03em; }}
  .clause-note {{ font-size:13px; color:#c8d8f0; margin-top:4px; }}

  /* Fast Eyes */
  .pace-track {{ width:100%; height:6px; background:var(--surface2); border-radius:4px; overflow:hidden; margin:10px 0 6px; }}
  .pace-fill {{ height:100%; width:0%; background:var(--gold); transition:width 0.05s linear; }}
  .pace-fill.over {{ background:var(--red); }}
  .subtabs {{ display:flex; gap:8px; margin-bottom:14px; }}
</style>
</head>
<body>
<main>
  <h1>{title}</h1>
  <p class="subtitle">Phonology guide, forced-parsing ear &amp; eye drills, multi-clause unfolding, and fast unvocalized chunks.</p>

  <div class="tabs" role="tablist">
    <button class="tab active" data-tab="guide">1. Guide</button>
    <button class="tab" data-tab="drills">2. Drills</button>
    <button class="tab" data-tab="lab">3. Clauses</button>
    <a class="tab" href="rwl/">4. RWL ↗</a>
  </div>

  <!-- TAB 1: REFERENCE GUIDE -->
  <div id="tab-guide" class="panel active">
    <nav class="toc">{nav}</nav>
    {body}
  </div>

  <!-- TAB 2: FORCED-PARSING DRILLS -->
  <div id="tab-drills" class="panel">
    <div class="controls">
      <div class="pill-group" id="drill-mode-group">
        <button class="pill active" data-dmode="ear">By Ear (audio first)</button>
        <button class="pill" data-dmode="read">Unvocalized Reading (silent)</button>
      </div>
      <div class="pill-group" id="drill-rate-group">
        <button class="pill active" data-drate="slow">Slow (-30%)</button>
        <button class="pill" data-drate="normal">Normal (1.0×)</button>
      </div>
    </div>
    <div class="controls">
      <div class="pill-group" id="drill-cat-group"></div>
    </div>
    <div class="stat-bar">
      <span id="drill-progress"></span>
      <span id="drill-score"></span>
    </div>
    <div class="card" id="drill-card"></div>
  </div>

  <!-- TAB 3: CLAUSE UNFOLDING + FAST EYES -->
  <div id="tab-lab" class="panel">
    <div class="subtabs">
      <button class="pill active" data-sub="clauses">Clause Unfolding (long MSA)</button>
      <button class="pill" data-sub="fast">Fast Eyes (40 unvocalized chunks)</button>
    </div>

    <div id="sub-clauses">
      <div class="controls">
        <button class="pill" id="clause-vowels-btn">Vowels: OFF (real text)</button>
        <button class="pill" id="clause-prev-btn">← Prev</button>
        <span id="clause-counter" style="font-size:13px;color:var(--dim);"></span>
        <button class="pill" id="clause-next-btn">Next →</button>
      </div>
      <div class="card" id="clause-card"></div>
    </div>

    <div id="sub-fast" style="display:none;">
      <div class="controls">
        <span style="font-size:13px;color:var(--dim);">Target pace:</span>
        <div class="pill-group" id="fast-pace-group">
          <button class="pill" data-ms="1500">1.5s</button>
          <button class="pill active" data-ms="2000">2.0s</button>
          <button class="pill" data-ms="3000">3.0s</button>
        </div>
        <button class="pill" id="fast-restart-btn">Shuffle all 40</button>
      </div>
      <div class="stat-bar">
        <span id="fast-progress"></span>
        <span id="fast-score"></span>
      </div>
      <div class="card" id="fast-card"></div>
    </div>
  </div>
</main>
<audio id="player"></audio>
<script>
const APP = {app_data};
const player = document.getElementById('player');
let playingBtn = null;

function playAudio(src, btn) {{
  if (playingBtn) playingBtn.classList.remove('playing');
  playingBtn = btn || null;
  if (playingBtn) playingBtn.classList.add('playing');
  player.src = src;
  player.play().catch(() => {{}});
}}
player.addEventListener('ended', () => {{
  if (playingBtn) playingBtn.classList.remove('playing');
  playingBtn = null;
}});

// Pair comparison: play each clip in turn with a short gap; any other click cancels it
let seqToken = 0;
document.addEventListener('click', e => {{ if (!e.target.closest('button[data-seq]')) seqToken++; }}, true);
document.querySelectorAll('button[data-seq]').forEach(b => b.addEventListener('click', () => {{
  const seq = b.dataset.seq.split('|');
  const token = ++seqToken;
  let i = 0;
  const next = () => {{
    if (token !== seqToken || i >= seq.length) return;
    playAudio(seq[i++], b);
    player.addEventListener('ended', () => setTimeout(next, 700), {{ once: true }});
  }};
  next();
}}));

// Guide audio buttons
document.querySelectorAll('button[data-src]').forEach(b => b.addEventListener('click', () => {{
  playAudio(b.dataset.src, b);
}}));

// Top-level tabs
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => {{
  document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
  document.querySelectorAll('.panel').forEach(x => x.classList.remove('active'));
  t.classList.add('active');
  document.getElementById('tab-' + t.dataset.tab).classList.add('active');
  player.pause();
  if (t.dataset.tab === 'drills' && !drillState.initialized) {{
    drillState.initialized = true;
    resetDrillQueue(false);
  }}
  if (t.dataset.tab === 'lab' && !clauseState.initialized) {{
    clauseState.initialized = true;
    renderClause();
  }}
}}));

function shuffle(arr) {{
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {{
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }}
  return a;
}}
function esc(s) {{
  return String(s).replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}

// ── TAB 2: FORCED-PARSING DRILLS ──────────────────────────────────────────
const drillState = {{
  initialized: false,
  mode: 'ear',
  rate: 'slow',
  cat: 'all',
  queue: [],
  idx: 0,
  correct: 0,
  answered: 0,
  missed: [],
  locked: false,
  order: [],
}};

const catGroup = document.getElementById('drill-cat-group');
APP.categories.forEach(c => {{
  const b = document.createElement('button');
  b.className = 'pill' + (c.id === 'all' ? ' active' : '');
  b.textContent = c.label;
  b.dataset.cat = c.id;
  b.addEventListener('click', () => {{
    catGroup.querySelectorAll('.pill').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    drillState.cat = c.id;
    resetDrillQueue(false);
  }});
  catGroup.appendChild(b);
}});

document.querySelectorAll('#drill-mode-group .pill').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('#drill-mode-group .pill').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  drillState.mode = b.dataset.dmode;
  document.getElementById('drill-rate-group').style.display = drillState.mode === 'ear' ? 'flex' : 'none';
  resetDrillQueue(false);
}}));

document.querySelectorAll('#drill-rate-group .pill').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('#drill-rate-group .pill').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  drillState.rate = b.dataset.drate;
}}));

function resetDrillQueue(onlyMissed) {{
  let pool;
  if (onlyMissed) {{
    pool = drillState.missed.slice();
  }} else {{
    pool = APP.drills.filter(d =>
      (drillState.cat === 'all' || d.cat === drillState.cat) &&
      (drillState.mode === 'ear' || d.modes === 'both')
    );
  }}
  drillState.queue = shuffle(pool);
  drillState.idx = 0;
  drillState.correct = 0;
  drillState.answered = 0;
  drillState.missed = [];
  renderDrill();
}}

function renderDrill() {{
  const card = document.getElementById('drill-card');
  const prog = document.getElementById('drill-progress');
  const score = document.getElementById('drill-score');
  if (drillState.idx >= drillState.queue.length) {{
    const pct = drillState.answered ? Math.round((drillState.correct / drillState.answered) * 100) : 0;
    prog.textContent = 'Round complete';
    score.textContent = `${{drillState.correct}} / ${{drillState.answered}} (${{pct}}%)`;
    card.innerHTML = `
      <div style="text-align:center;padding:12px 0;">
        <div class="badge">Done</div>
        <div style="font-size:22px;font-weight:700;margin:6px 0;">${{drillState.correct}} / ${{drillState.answered}} (${{pct}}%)</div>
        <p style="color:var(--dim);font-size:14px;">${{drillState.missed.length ? drillState.missed.length + ' missed — retry them while fresh.' : 'Clean sweep.'}}</p>
        <div class="btns" style="justify-content:center;">
          ${{drillState.missed.length ? '<button class="primary" id="retry-missed-btn">Retry missed (' + drillState.missed.length + ')</button>' : ''}}
          <button id="restart-drill-btn">New shuffled round</button>
        </div>
      </div>`;
    const rm = document.getElementById('retry-missed-btn');
    if (rm) rm.addEventListener('click', () => resetDrillQueue(true));
    document.getElementById('restart-drill-btn').addEventListener('click', () => resetDrillQueue(false));
    return;
  }}

  const item = drillState.queue[drillState.idx];
  drillState.locked = false;
  drillState.order = shuffle([0, 1, 2, 3].slice(0, item.options.length));
  prog.textContent = `Item ${{drillState.idx + 1}} of ${{drillState.queue.length}}`;
  score.textContent = drillState.answered ? `${{drillState.correct}} / ${{drillState.answered}} correct` : (drillState.mode === 'ear' ? 'Listen first — Arabic hidden' : 'Unvocalized — no vowels');

  const promptHtml = drillState.mode === 'ear'
    ? `<div class="btns" style="margin-top:0;">
         <button class="primary" id="play-drill-btn">▶ Play (${{drillState.rate}})</button>
         <button id="play-alt-btn">Play ${{drillState.rate === 'slow' ? 'normal' : 'slow'}}</button>
       </div>
       <div class="ear-hint">Listen and choose the exact meaning. All options share the same content words.</div>`
    : `<div class="ar big" lang="ar" dir="rtl">${{esc(item.bare)}}</div>
       <div class="ear-hint">Read unvocalized — rely on structure, prefixes, suffixes, and prepositions.</div>`;

  const optsHtml = drillState.order.map((origIdx, pos) =>
    `<button class="opt" data-orig="${{origIdx}}">${{esc(item.options[origIdx])}}</button>`
  ).join('');

  card.innerHTML = `
    <div class="prompt-box">${{promptHtml}}</div>
    <div class="opt-list">${{optsHtml}}</div>
    <div id="drill-fb"></div>`;

  if (drillState.mode === 'ear') {{
    const pBtn = document.getElementById('play-drill-btn');
    const aBtn = document.getElementById('play-alt-btn');
    pBtn.addEventListener('click', () => playAudio(item[drillState.rate], pBtn));
    aBtn.addEventListener('click', () => playAudio(item[drillState.rate === 'slow' ? 'normal' : 'slow'], aBtn));
    playAudio(item[drillState.rate], pBtn);
  }}

  card.querySelectorAll('.opt').forEach(btn => btn.addEventListener('click', () => {{
    if (drillState.locked) return;
    drillState.locked = true;
    const picked = Number(btn.dataset.orig);
    const ok = picked === item.ans;
    drillState.answered++;
    if (ok) drillState.correct++;
    else drillState.missed.push(item);

    card.querySelectorAll('.opt').forEach(b => {{
      b.disabled = true;
      const o = Number(b.dataset.orig);
      if (o === item.ans) b.classList.add('correct');
      else if (o === picked && !ok) b.classList.add('wrong');
    }});

    document.getElementById('drill-score').textContent = `${{drillState.correct}} / ${{drillState.answered}} correct`;
    const fb = document.getElementById('drill-fb');
    fb.innerHTML = `
      <div class="feedback ${{ok ? 'ok' : 'bad'}}">
        <div class="ar" lang="ar" dir="rtl">${{esc(item.ar)}}</div>
        <div class="heard">${{esc(item.heard)}}</div>
        <div class="cue">${{esc(item.cue)}}</div>
        <div class="btns">
          <button id="fb-slow">▶ Slow</button>
          <button id="fb-norm">▶ Normal</button>
          <button class="primary" id="drill-next-btn" style="margin-left:auto;">Next →</button>
        </div>
      </div>`;
    document.getElementById('fb-slow').addEventListener('click', e => playAudio(item.slow, e.target));
    document.getElementById('fb-norm').addEventListener('click', e => playAudio(item.normal, e.target));
    document.getElementById('drill-next-btn').addEventListener('click', () => {{
      drillState.idx++;
      renderDrill();
    }});
  }}));
}}

// ── TAB 3A: CLAUSE UNFOLDING ──────────────────────────────────────────────
const clauseState = {{ initialized: false, idx: 0, shown: 1, vowels: false }};

document.querySelectorAll('#tab-lab .subtabs .pill').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('#tab-lab .subtabs .pill').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  const sub = b.dataset.sub;
  document.getElementById('sub-clauses').style.display = sub === 'clauses' ? 'block' : 'none';
  document.getElementById('sub-fast').style.display = sub === 'fast' ? 'block' : 'none';
  if (sub === 'fast' && !fastState.initialized) {{
    fastState.initialized = true;
    resetFast(false);
  }}
}}));

document.getElementById('clause-vowels-btn').addEventListener('click', e => {{
  clauseState.vowels = !clauseState.vowels;
  e.target.textContent = clauseState.vowels ? 'Vowels: ON' : 'Vowels: OFF (real text)';
  e.target.classList.toggle('active', clauseState.vowels);
  renderClause();
}});
document.getElementById('clause-prev-btn').addEventListener('click', () => {{
  clauseState.idx = (clauseState.idx - 1 + APP.clauses.length) % APP.clauses.length;
  clauseState.shown = 1;
  renderClause();
}});
document.getElementById('clause-next-btn').addEventListener('click', () => {{
  clauseState.idx = (clauseState.idx + 1) % APP.clauses.length;
  clauseState.shown = 1;
  renderClause();
}});

function renderClause() {{
  const item = APP.clauses[clauseState.idx];
  document.getElementById('clause-counter').textContent = `${{clauseState.idx + 1}} / ${{APP.clauses.length}} · ${{item.word_count}} words`;
  const shownClauses = item.clauses.slice(0, clauseState.shown);
  const combined = shownClauses.map(c => clauseState.vowels ? c.ar : c.bare).join(' ');
  const isFull = clauseState.shown >= item.clauses.length;

  const listHtml = shownClauses.map(c => `
    <div class="clause-item">
      <div class="clause-role">${{esc(c.role)}}</div>
      <div class="ar" lang="ar" dir="rtl" style="font-size:26px;">${{esc(clauseState.vowels ? c.ar : c.bare)}}</div>
      <div class="en">${{esc(c.gloss)}}</div>
      <div class="clause-note">${{esc(c.note)}}</div>
    </div>`).join('');

  const card = document.getElementById('clause-card');
  card.innerHTML = `
    <div class="badge">${{esc(item.title)}}</div>
    <div class="ar" lang="ar" dir="rtl" style="font-size:29px;margin:8px 0 12px;padding-bottom:10px;border-bottom:1px solid var(--border);">${{esc(combined)}}</div>
    ${{listHtml}}
    <div class="btns" style="margin-top:14px;">
      ${{!isFull ? '<button class="primary" id="unfold-btn">Add next clause (' + clauseState.shown + '/' + item.clauses.length + ') →</button>' : '<span style="color:var(--green);font-size:14px;align-self:center;">Full sentence unfolded</span>'}}
      <button id="cl-slow">▶ Hear full (slow)</button>
      <button id="cl-norm">▶ Hear full (normal)</button>
    </div>`;

  const ub = document.getElementById('unfold-btn');
  if (ub) ub.addEventListener('click', () => {{ clauseState.shown++; renderClause(); }});
  document.getElementById('cl-slow').addEventListener('click', e => playAudio(item.slow, e.target));
  document.getElementById('cl-norm').addEventListener('click', e => playAudio(item.normal, e.target));
}}

// ── TAB 3B: FAST EYES (UNVOCALIZED CHUNK FLUSH) ───────────────────────────
const fastState = {{
  initialized: false,
  paceMs: 2000,
  queue: [],
  idx: 0,
  instant: 0,
  done: 0,
  slowList: [],
  revealed: false,
  timer: null,
  startedAt: 0,
}};

document.querySelectorAll('#fast-pace-group .pill').forEach(b => b.addEventListener('click', () => {{
  document.querySelectorAll('#fast-pace-group .pill').forEach(x => x.classList.remove('active'));
  b.classList.add('active');
  fastState.paceMs = Number(b.dataset.ms);
}}));
document.getElementById('fast-restart-btn').addEventListener('click', () => resetFast(false));

function stopFastTimer() {{
  if (fastState.timer) {{ clearInterval(fastState.timer); fastState.timer = null; }}
}}

function resetFast(onlySlow) {{
  stopFastTimer();
  fastState.queue = shuffle(onlySlow ? fastState.slowList : APP.fast);
  fastState.idx = 0;
  fastState.instant = 0;
  fastState.done = 0;
  fastState.slowList = [];
  renderFast();
}}

function renderFast() {{
  stopFastTimer();
  const card = document.getElementById('fast-card');
  const prog = document.getElementById('fast-progress');
  const score = document.getElementById('fast-score');
  if (fastState.idx >= fastState.queue.length) {{
    const pct = fastState.done ? Math.round((fastState.instant / fastState.done) * 100) : 0;
    prog.textContent = 'Flush complete';
    score.textContent = `${{fastState.instant}} / ${{fastState.done}} instant (${{pct}}%)`;
    card.innerHTML = `
      <div style="text-align:center;padding:12px 0;">
        <div class="badge">Speed flush done</div>
        <div style="font-size:22px;font-weight:700;margin:6px 0;">${{fastState.instant}} / ${{fastState.done}} instant (${{pct}}%)</div>
        <div class="btns" style="justify-content:center;">
          ${{fastState.slowList.length ? '<button class="primary" id="fast-retry-slow">Retry slow (' + fastState.slowList.length + ')</button>' : ''}}
          <button id="fast-all-again">Run all 40 again</button>
        </div>
      </div>`;
    const rs = document.getElementById('fast-retry-slow');
    if (rs) rs.addEventListener('click', () => resetFast(true));
    document.getElementById('fast-all-again').addEventListener('click', () => resetFast(false));
    return;
  }}

  const item = fastState.queue[fastState.idx];
  fastState.revealed = false;
  fastState.startedAt = performance.now();
  prog.textContent = `Chunk ${{fastState.idx + 1}} of ${{fastState.queue.length}}`;
  score.textContent = fastState.done ? `${{fastState.instant}} / ${{fastState.done}} instant` : 'Read fast — no vowels';

  card.innerHTML = `
    <div style="text-align:center;padding:12px 0;">
      <div class="ar big" lang="ar" dir="rtl" style="font-size:44px;">${{esc(item.bare)}}</div>
      <div class="pace-track"><div class="pace-fill" id="pace-fill"></div></div>
      <div id="fast-elapsed" style="font-size:12px;color:var(--dim);">0.0 s</div>
      <div class="btns" style="justify-content:center;margin-top:16px;" id="fast-actions">
        <button class="primary" id="fast-reveal-btn" style="min-width:160px;">Reveal</button>
      </div>
      <div id="fast-back" style="display:none;margin-top:14px;padding-top:12px;border-top:1px solid var(--border);text-align:left;">
        <div class="ar" lang="ar" dir="rtl" style="font-size:32px;text-align:center;">${{esc(item.ar)}}</div>
        <div style="text-align:center;font-size:17px;font-weight:600;color:var(--gold);margin:4px 0 8px;">${{esc(item.gloss)}}</div>
        <div class="ar" lang="ar" dir="rtl" style="font-size:24px;color:var(--dim);text-align:center;">${{esc(item.ex_ar)}}</div>
        <div class="btns" style="justify-content:center;margin-top:12px;">
          <button id="fast-play-norm">▶ Normal</button>
          <button id="fast-play-slow">▶ Slow</button>
        </div>
        <div class="btns" style="justify-content:center;margin-top:12px;">
          <button class="warn" id="fast-slow-btn" style="flex:1;">Slow / Missed</button>
          <button class="good" id="fast-inst-btn" style="flex:1;">Instant ✓</button>
        </div>
      </div>
    </div>`;

  const fill = document.getElementById('pace-fill');
  const elap = document.getElementById('fast-elapsed');
  fastState.timer = setInterval(() => {{
    const dt = performance.now() - fastState.startedAt;
    const pct = Math.min(100, (dt / fastState.paceMs) * 100);
    fill.style.width = pct + '%';
    if (dt > fastState.paceMs) fill.classList.add('over');
    elap.textContent = (dt / 1000).toFixed(1) + ' s';
  }}, 50);

  document.getElementById('fast-reveal-btn').addEventListener('click', () => {{
    stopFastTimer();
    fastState.revealed = true;
    document.getElementById('fast-actions').style.display = 'none';
    document.getElementById('fast-back').style.display = 'block';
  }});
  document.getElementById('fast-play-norm').addEventListener('click', e => playAudio(item.normal, e.target));
  document.getElementById('fast-play-slow').addEventListener('click', e => playAudio(item.slow, e.target));
  document.getElementById('fast-inst-btn').addEventListener('click', () => {{
    fastState.done++; fastState.instant++; fastState.idx++; renderFast();
  }});
  document.getElementById('fast-slow-btn').addEventListener('click', () => {{
    fastState.done++; fastState.slowList.push(item); fastState.idx++; renderFast();
  }});
}}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    asyncio.run(build())
