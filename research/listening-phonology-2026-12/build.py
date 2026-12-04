"""Build the listening phonology page: audio for every example, then index.html.

Run from the repo root with the backend venv (needs edge-tts):
  backend/.venv/bin/python research/listening-phonology-2026-12/build.py
Audio is cached in audio/ by text and rate; rerunning only makes missing clips.
"""
import asyncio
import hashlib
import html
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "backend"))

import edge_tts  # noqa: E402

from content import SECTIONS, TITLE  # noqa: E402

VOICE = "ar-SA-ZariyahNeural"
RATES = {"slow": "-30%", "normal": "+0%"}
AUDIO = HERE / "audio"


def spoken(text: str) -> str:
    """Case endings dropped on every word but particles, as in spontaneous speech."""
    from app.services.listening_ladder import _drop_case

    particles = {"إِلَى", "فِي", "مِنْ", "عَنْ", "وَ"}
    # Dictionary forms for the verbs in the spoken examples, so person endings are kept as in the app.
    lemmas = {"ذَهَبْتُ": "ذهب", "وَاشْتَرَيْتُ": "اشترى"}
    return " ".join(t if t in particles else _drop_case(t, lemmas.get(t)) for t in text.split())


def clip_name(text: str, rate: str) -> str:
    return hashlib.sha256(f"{VOICE}|{rate}|{text}".encode()).hexdigest()[:16] + ".mp3"


async def make_clip(text: str, rate: str) -> str:
    name = clip_name(text, rate)
    path = AUDIO / name
    if not path.exists():
        data = b""
        async for chunk in edge_tts.Communicate(text, VOICE, rate=rate).stream():
            if chunk["type"] == "audio":
                data += chunk["data"]
        path.write_bytes(data)
    return f"audio/{name}"


async def build() -> None:
    AUDIO.mkdir(exist_ok=True)
    parts = []
    for section in SECTIONS:
        rules_html = []
        for rule in section["rules"]:
            examples_html = []
            for arabic, heard, english in rule["examples"]:
                buttons = []
                for label, rate in RATES.items():
                    src = await make_clip(arabic, rate)
                    buttons.append(f'<button data-src="{src}">{label}</button>')
                if section["id"] == "speech":
                    src = await make_clip(spoken(arabic), RATES["slow"])
                    buttons.append(f'<button data-src="{src}">no endings</button>')
                examples_html.append(
                    f'<div class="ex"><div class="ar" lang="ar" dir="rtl">{html.escape(arabic)}</div>'
                    f'<div class="heard">{html.escape(heard)}</div>'
                    f'<div class="en">{html.escape(english)}</div>'
                    f'<div class="btns">{"".join(buttons)}</div></div>'
                )
            rules_html.append(f'<div class="rule"><p>{html.escape(rule["rule"])}</p>{"".join(examples_html)}</div>')
        parts.append(f'<section id="{section["id"]}"><h2>{html.escape(section["title"])}</h2>{"".join(rules_html)}</section>')
    nav = "".join(f'<a href="#{s["id"]}">{html.escape(s["title"])}</a>' for s in SECTIONS)
    (HERE / "index.html").write_text(PAGE.format(title=html.escape(TITLE), nav=nav, body="".join(parts)), encoding="utf-8")
    print(f"wrote {HERE / 'index.html'}; {len(list(AUDIO.glob('*.mp3')))} clips")


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Scheherazade+New:wght@400;700&display=swap" rel="stylesheet">
<style>
  :root {{ --bg:#12121f; --surface:#1a1a2e; --border:#2a2a45; --text:#e8e6e0; --dim:#9a98a0; --gold:#d4a056; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font:16px/1.55 -apple-system, system-ui, sans-serif; }}
  main {{ max-width:720px; margin:0 auto; padding:20px 16px 80px; }}
  h1 {{ font-size:24px; margin:8px 0 12px; }}
  nav {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:24px; }}
  nav a {{ color:var(--gold); text-decoration:none; font-size:14px; border:1px solid var(--border); border-radius:12px; padding:3px 10px; }}
  h2 {{ font-size:19px; color:var(--gold); margin:32px 0 8px; }}
  .rule p {{ margin:12px 0 10px; }}
  .ex {{ background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:12px 14px; margin:8px 0; }}
  .ar {{ font-family:'Scheherazade New', serif; font-size:30px; line-height:1.7; text-align:right; }}
  .heard {{ font-family:ui-monospace, Menlo, monospace; color:var(--gold); font-size:15px; margin-top:2px; }}
  .en {{ color:var(--dim); font-size:14px; margin-top:2px; }}
  .btns {{ display:flex; gap:8px; margin-top:8px; }}
  button {{ background:transparent; color:var(--text); border:1px solid var(--border); border-radius:10px; min-height:40px; padding:0 14px; font-size:14px; }}
  button.playing {{ border-color:var(--gold); color:var(--gold); }}
</style>
</head>
<body>
<main>
<h1>{title}</h1>
<nav>{nav}</nav>
{body}
</main>
<audio id="player"></audio>
<script>
  const player = document.getElementById('player');
  let current = null;
  document.querySelectorAll('button[data-src]').forEach(b => b.addEventListener('click', () => {{
    if (current) current.classList.remove('playing');
    current = b; b.classList.add('playing');
    player.src = b.dataset.src; player.play();
  }}));
  player.addEventListener('ended', () => current && current.classList.remove('playing'));
</script>
</body>
</html>
"""

if __name__ == "__main__":
    asyncio.run(build())
