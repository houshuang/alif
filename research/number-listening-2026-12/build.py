"""Build the number-listening page: clips, blind digit check, index.html.

    backend/.venv/bin/python research/number-listening-2026-12/build.py          # clips + page
    GEMINI_API_KEY=... backend/.venv/bin/python .../build.py --check             # also hear every new clip

--check stores each verdict in checked.json by clip name; a clip heard as another number is left off the page.
"""
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

from audio import clip_name, listen, make_clips
from content import VOICES, build_items

HERE = Path(__file__).resolve().parent
CHECKED = HERE / "checked.json"


def digits(text: str) -> str:
    return "".join(c for c in str(text) if c.isdigit())


async def main() -> None:
    items = build_items()
    jobs = {(voice, voiced) for item in items for voice, _, _, voiced in item["clips"]}
    await make_clips(jobs)
    checked: dict[str, str] = json.loads(CHECKED.read_text()) if CHECKED.exists() else {}
    if "--check" in sys.argv:
        todo = sorted({clip_name(v, t) for v, t in jobs} - checked.keys())
        for start in range(0, len(todo), 240):
            heard = await listen(todo[start:start + 240])
            checked |= {name: str(row["digits"]) for name, row in heard.items()}
            CHECKED.write_text(json.dumps(checked, indent=0, sort_keys=True))
            print(f"checked {min(start + 240, len(todo))}/{len(todo)}", flush=True)
    dropped, unchecked, out = [], 0, []
    for item in items:
        clips = []
        for voice, style, text, voiced in item["clips"]:
            name = clip_name(voice, voiced)
            if name not in checked:
                unchecked += 1
            elif digits(checked[name]) != item["a"]:
                dropped.append((item["id"], voice, voiced, checked[name]))
                continue
            clips.append([name[:-4], text, " · ".join(x for x in (VOICES[voice], style) if x)])
        if clips:
            out.append({**item, "clips": clips})
        else:
            print("NO CLIPS LEFT", item["id"])
    page = (HERE / "template.html").read_text().replace("/*ITEMS*/[]", json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    (HERE / "index.html").write_text(page)
    for row in dropped:
        print("dropped", *row)
    print(len(out), "items,", sum(len(i["clips"]) for i in out), "clips;", len(dropped), "dropped,", unchecked, "unchecked;", dict(Counter(i["g"] for i in out)))


if __name__ == "__main__":
    asyncio.run(main())
