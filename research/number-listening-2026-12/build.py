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
from learn import steps
from numbers_ar import pieces
from translit import MARKS, translit

HERE = Path(__file__).resolve().parent
CHECKED = HERE / "checked.json"
TEACHER, SLOW = "ar-SA-Zariyah", "-30%"


def digits(text: str) -> str:
    return "".join(c for c in str(text) if c.isdigit())


def said(text: str) -> str:
    """Transliteration as heard: the last word loses its short ending."""
    if text.endswith("ثَمَانٍ"):
        return translit(text[:-1] + "\u0650ي")
    if text.endswith("اً"):
        return translit(text)
    bare = text.rstrip("".join(MARKS))
    return translit(bare + ("\u0651" if "\u0651" in text[len(bare):] else ""))


def teacher_clip(item: dict) -> tuple[str, str]:
    """(text, voiced) for the slow clip that introduces an item: its plain everyday form."""
    plain = [c for c in item["clips"] if c[1] == "everyday" and not c[2].startswith(("فِي", "سَنَة"))]
    best = next((c for c in plain if "ِيَّات" in c[2]), plain[0])
    return best[2], best[3]


async def main() -> None:
    items = build_items()
    path = steps(items)
    by_id = {i["id"]: i for i in items}
    taught = {e for step in path for e in step["teach"] if "|" not in e}
    for item_id in taught:
        by_id[item_id]["teach"] = teacher_clip(by_id[item_id])
    jobs = {(voice, voiced, "+0%") for item in items for voice, _, _, voiced in item["clips"]}
    jobs |= {(TEACHER, by_id[i]["teach"][1], SLOW) for i in taught}
    await make_clips(jobs)
    checked: dict[str, str] = json.loads(CHECKED.read_text()) if CHECKED.exists() else {}
    if "--check" in sys.argv:
        todo = sorted({clip_name(*job) for job in jobs} - checked.keys())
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
            clips.append([name[:-4], text, " · ".join(x for x in (VOICES[voice], style) if x)]
                         + ([said(text)] if item["g"] != "sen" else []))
        if "teach" in item:
            text, voiced = item.pop("teach")
            name = clip_name(TEACHER, voiced, SLOW)
            if digits(checked.get(name, "")) != item["a"]:
                print("CHECK TEACHING CLIP", item["id"], voiced, checked.get(name))
            item["t"] = [name[:-4], text, "slow", said(text)]
        if item["g"] in ("n99", "n999", "big", "y20", "yold") and len(parts := pieces(int(item["a"]))) > 1:
            heard = iter(translit(" ".join(word for _, word in parts)).split())
            item["p"] = [[value, word, " ".join(next(heard) for _ in word.split())] for value, word in parts]
        if clips:
            out.append({**item, "clips": clips})
        else:
            print("NO CLIPS LEFT", item["id"])
    page = (HERE / "template.html").read_text().replace("/*ITEMS*/[]", json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    have = {(i["id"], c[2].split(" · ")[-1]) for i in out for c in i["clips"]}
    for step in path:
        step["ask"] = [e for e in step.get("ask", []) if "|" not in e or tuple(e.split("|")) in have]
        missing = [e for e in step["teach"] if "|" in e and tuple(e.split("|")) not in have]
        assert not missing, missing
    page = page.replace("/*STEPS*/[]", json.dumps(path, ensure_ascii=False, separators=(",", ":")))
    (HERE / "index.html").write_text(page)
    for row in dropped:
        print("dropped", *row)
    print(len(out), "items,", sum(len(i["clips"]) for i in out), "clips;", len(dropped), "dropped,", unchecked, "unchecked;", dict(Counter(i["g"] for i in out)))


if __name__ == "__main__":
    asyncio.run(main())
