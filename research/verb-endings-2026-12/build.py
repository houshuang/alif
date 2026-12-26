"""Build index.html, one self-contained file (font and audio inlined).

  backend/.venv/bin/python research/verb-endings-2026-12/build.py
Needs fonttools + brotli and the Scheherazade New font from backend/data/fonts of the main checkout
(or FONT=<path>). Clips come from clips.py and are cached in audio/.
"""
import asyncio
import base64
import html
import json
import os
import re
from pathlib import Path

from fontTools import subset

import content as C
import explain as E
from clips import make, path, sentences, single_forms
from forms import english, form, table
from voice import TAG, plain, say, voice, vowelled

HERE = Path(__file__).resolve().parent
FONT = Path(os.environ.get("FONT", "/Users/stian/src/alif/backend/data/fonts/ScheherazadeNew/ScheherazadeNew-Regular.ttf"))
AR = re.compile("[\u0600-\u06ff…]*[\u0600-\u06ff][\u0600-\u06ff…]*(?: [\u0600-\u06ff]+)*")
audio: dict[str, str] = {}


def clip(markup: str) -> str:
    p = path(voice(markup))
    audio[p.stem] = base64.b64encode(p.read_bytes()).decode()
    return p.stem


def colour(markup: str) -> str:
    return TAG.sub(r'<span class="\1">\2</span>', markup)


def text(s: str) -> str:
    """English with each Arabic stretch isolated and set in the Arabic font."""
    return AR.sub(lambda m: f'<bdi class="ar" lang="ar">{m.group(0)}</bdi>', html.escape(s, quote=False))


def ar(markup: str) -> str:
    return f'<span class="ar" lang="ar">{colour(markup)}</span>'


def play(markup: str) -> str:
    return f'<button class="play" data-a="{clip(markup)}" aria-label="Play">▶</button>'


def form_card(markup: str, en: str, said: str | None = None, avoid: str | None = None) -> str:
    no = f'<div class="no">not {html.escape(avoid)}</div>' if avoid else ""
    return (f'<div class="form">{ar(markup)}<div class="say">{said or say(markup)}</div>{no}'
            f'<div class="en">{text(en)}</div>{play(markup)}</div>')


def pair_card(sides: list) -> str:
    out = ""
    for markup, en, chosen in sides:
        miss = f'<div class="miss">You chose: {html.escape(chosen)}</div>' if chosen else ""
        out += f'<div class="side"><div class="line">{ar(markup)}{play(markup)}</div>{html.escape(en)}{miss}</div>'
    return f'<div class="card">{out}</div>'


TA = ["I", "you (man)", "you (woman)", "she"]
PLURALS = ["we", "you (several)", "they"]


def plural(tense: str, doer: str, receiver: str) -> str:
    return form_card(form("hear", tense, doer, receiver), english("hear", tense, doer, receiver))


def who_tab() -> str:
    cell = lambda s: "<br>".join(ar(x) for x in s.split(" / "))  # noqa: E731
    rows = "".join(
        f'<tr{" class=we" if w.startswith("we") else ""}><td>{w}</td><td class="d">{cell(a)}</td><td class="d">{cell(b)}</td><td class="r">{cell(c)}</td></tr>'
        for w, a, b, c in C.ENDINGS)
    pills = lambda key, items: "".join(f'<button class="pill" data-set="{key}={v}">{lab}</button>' for v, lab in items)  # noqa: E731
    opts = lambda key, items: "".join(f'<button class="opt" data-set="{key}={x}">{x}</button>' for x in items)  # noqa: E731
    na = "".join(f'<li><p>{text(rule)}</p><div class="forms">{"".join(form_card(m, e) for m, e in ex)}</div></li>' for rule, ex in C.NA_TESTS)
    return f"""
<h1>Who did it to whom</h1>
<div class="card"><div class="big ar">{colour("زَارُ{d|و}{r|نَا}")}</div>
<p class="center"><span class="d">they</span> visited <span class="r">us</span></p></div>
<p>An Arabic verb has two places for people. The first belongs to the <b class="d">doer</b>. The second, always at the very end, belongs to the <b class="r">receiver</b>. Each place has its own set of endings:</p>
<div class="card"><table><tr><th></th><th class="d">does it, past</th><th class="d">does it, present</th><th class="r">receives it</th></tr>{rows}</table></div>
<p>Only {text("ـنا")} is in both sets. All the others tell you the role by themselves: {text("ـها")} on a verb is always <i>her</i>, never <i>she</i>. {text("ـهم")} is always <i>them</i>, never <i>they</i>. {text("ـتم")} does it, {text("ـكم")} receives it.</p>
<button class="go" data-quiz="forms">Quiz: read the ending</button>

<h2>Which plural: we, you or they?</h2>
<p>In the past, look at the <b>end</b>. Each plural has its own letter, and {text("و")} without {text("ـتم")} before it is always <i>they</i>:</p>
<div class="forms">{"".join(plural("past", d, "nobody") for d in PLURALS)}</div>
<p>With a pronoun attached, {text("ـوا")} loses its alif, and {text("ـتم")} becomes {text("ـتمو")}. That second {text("و")} is only a link. So look for the {text("ت")} first: {text("ـتمو")} is <i>you</i>, {text("ـو")} alone is <i>they</i>.</p>
<div class="forms">{"".join(plural("past", d, "them") for d in PLURALS)}</div>
<p>In the present, look at the <b>front</b>. {text("ـون")} only says that they are several. The first letter says who: {text("يـ")} they, {text("تـ")} you. We is {text("نـ")}, with no {text("ـون")}.</p>
<div class="forms">{"".join(plural("present", d, "them") for d in PLURALS)}</div>

<h2>{text("ـت")} in the past: I, you or she?</h2>
<p>Only the vowel marks tell these four apart. In plain text they are all {text("سمعتهم")}:</p>
<div class="forms">{"".join(plural("past", d, "them") for d in TA)}</div>
<p>Without marks, the sentence decides. When a pronoun is attached, a woman named after the verb is the doer: {ar("سَمِعَتْ{r|هُمْ} {d|أُمِّي}")}, <i>my mother heard them</i>. Some verbs help you. If the middle is full, it is <i>she</i>. If it is short or changed, it is <i>I</i> or <i>you</i>:</p>
<div class="forms">{form_card("زَارَ{d|تْ}{r|هُمْ}", "she visited them")}{form_card("زُرْ{d|تُ}{r|هُمْ}", "I visited them")}{form_card("رَأَ{d|تْ}{r|هَا}", "she saw her")}{form_card("رَأَيْ{d|تُ}{r|هَا}", "I saw her")}</div>
<p>If there is no {text("ـت")} and no other ending, as in {text("سمعهم")}, it can only be <i>he</i>.</p>

<h2>A noun after the verb takes the free place</h2>
<ol>
<li>Look at the end of the verb. {text("ـه ـها ـهم ـك ـكم ـني")} means the receiver’s place is taken. <b>The noun that follows is then the doer:</b> {ar("زَارَ{r|هُمْ} {d|جَدِّي}")}, <i>my grandfather visited them</i>.</li>
<li>If the ending is a doer such as {text("ـوا")} or {text("ـتم")}, <b>the noun that follows is the receiver:</b> {ar("زَارُ{d|وا} {r|جَدِّي}")}, <i>they visited my grandfather</i>.</li>
<li>If nothing is attached, the noun can be either, and the sentence decides: {ar("زار جدي")} is <i>my grandfather visited</i> or <i>he visited my grandfather</i>.</li>
</ol>
<p>The verb does not tell you that a following doer is plural. Before its doer it stays singular: {ar("زَارَ{r|هُ} {d|أَوْلَادُهُ}")}, <i>his children visited him</i>. Verbs like {text("أعطى")} (give) can take a second receiver: {ar("أَعْطَا{r|نِي} {r|الْكِتَابَ}")}, <i>he gave me the book</i>.</p>

<h2>{text("ـه")} on both words: him and his</h2>
<p>On the verb, {text("ـه")} is <b class="r">him</b>, the receiver. On a noun, it is <b>his</b>, the owner, and says nothing about who does what. So check the verb first:</p>
<ol>
<li><b>The verb has {text("ـه")}:</b> the receiver’s place is taken, so the noun is the doer. {ar("يُحِبُّ{r|هُ} {d|أَوْلَادُهُ}")}, <i>his children love him</i>.</li>
<li><b>Only the noun has it:</b> with a verb that needs a receiver, the noun is normally that receiver. {ar("{d|يُ}حِبُّ {r|أَوْلَادَهُ}")}, <i>he loves his children</i>. With a verb that needs none, the noun is the doer: {ar("جَاءَ {d|أَبُوهُ}")}, <i>his father came</i>.</li>
</ol>
<p><i>Father</i> and <i>brother</i> show their role even without marks: {text("أبوه")} and {text("أخوه")} do it, {text("أباه")} and {text("أخاه")} receive it. {text("ـها")} and {text("ـهم")} work the same way: <i>her</i>, <i>them</i> on a verb, <i>her</i>, <i>their</i> on a noun.</p>
{"".join(pair_card(p) for p in C.HIM_HIS_PAIRS)}
<button class="go" data-quiz="himhis">Quiz: him or his?</button>

<h2>{text("ـنا")}: we or us?</h2>
<ol>{na}</ol>

<h2>Build a verb</h2>
<div class="card builder" id="builder">
<div class="pills">{pills("verb", [(k, text(v["label"]) + " " + v["base_en"]) for k, v in C.VERBS.items()])}{pills("tense", [("past", "past"), ("present", "present")])}</div>
<div id="b-out"></div>
<div class="pick"><div class="col d"><h3 class="d">Who does it?</h3>{opts("d", C.DOERS)}</div>
<div class="col r"><h3 class="r">Who receives it?</h3>{opts("r", C.RECEIVERS)}</div></div></div>

<h2>Other sentences you misread, next to what you read</h2>
{"".join(pair_card(p) for p in C.PAIRS)}

<h2>Talking to us, or us talking to them</h2>
<p>With verbs that need {text("لـ")} or {text("مع")}, the receiver hangs on that little word and the verb carries only the doer.</p>
{"".join(pair_card(p) for p in C.PREPOSITION_PAIRS)}
<button class="go" data-quiz="sentences">Quiz: read the sentence</button>
"""


def waw_tab() -> str:
    rules = lambda rs: "".join(  # noqa: E731
        f'<p>{text(rule)}</p><div class="forms">{"".join(form_card(a, en, said, no) for a, said, en, no in ex)}</div>' for rule, ex in rs)
    sets = "".join(f'<div class="forms">{"".join(form_card(a, en, said) for a, said, en in g)}</div>' for g in C.WAW_SETS)
    return f"""
<h1>Saying {text("ـوا")}</h1>
<h2>After a u: just a long ū</h2>{rules(C.WAW_RULES)}
<h2>When you do say w</h2>{rules(C.W_RULES)}
<h2>Hear the difference</h2>{sets}
<div class="pills"><button class="go" data-quiz="say">Quiz: how is it said?</button><button class="go" data-quiz="hear">Quiz: which did you hear?</button></div>
"""


def others(rows: list, sound: bool = False) -> list:
    return [{"html": colour(m), "en": en, **({"a": clip(m)} if sound else {})} for m, en in rows]


def people(markup: str) -> str:
    """Who is marked as doer and receiver in a sentence."""
    parts = {k: " … ".join(ar("{" + k + "|" + t + "}") for role, t in TAG.findall(markup) if role == k) for k in "dr"}
    doer = parts["d"] or "he, inside the verb"
    return f'<b class="d">Doer:</b> {doer} &nbsp; <b class="r">Receiver:</b> {parts["r"]}'


def decks() -> dict:
    forms = []
    for i, (m, tense, d, r, en, show, note) in enumerate(C.FORMS):
        steps, rows = E.ending(m, tense, d, r, note)
        forms.append({"id": f"f{i}", "kind": "two", "show": plain(m), "vow": vowelled(m), "full": bool(show), "html": colour(m), "say": say(m), "en": en,
                      "tense": tense, "d": d, "r": r, "why": [text(s) for s in steps], "others": others(rows), "a": clip(m)})
    four = lambda key, rows, arabic: [{"id": f"{key}{i}", "kind": "four", "show": plain(m), "vow": vowelled(m), "full": bool(show), "html": colour(m), "en": opts[0],
              "options": opts, "why": [people(m), text(note)], "a": clip(m),
              "others": others(list(zip(arabic[i], opts[1:], strict=True)))} for i, (m, opts, note, show) in enumerate(rows)]  # noqa: E731
    say_items = [{"id": f"y{i}", "kind": "say", "show": plain(m), "vow": m, "html": m, "en": en, "say": opts[0], "options": opts,
                  "why": [text(E.waw(m)), text(note)], "a": clip(m)} for i, (m, en, opts, note) in enumerate(C.SAY)]
    hear = []
    for g, group in enumerate(C.HEAR):
        for j, (m, en) in enumerate(group):
            choices = [x[0] for x in group if x[0] != m]
            hear.append({"id": f"h{g}-{j}", "kind": "hear", "plain": plain(m), "html": m, "en": en, "say": say(m),
                         "options": [m, *choices], "why": [E.HEAR[m]], "a": clip(m),
                         "others": others([x for x in group if x[0] != m], sound=True)})
    return {"forms": {"label": "Read the ending", "items": forms}, "sentences": {"label": "Read the sentence", "items": four("s", C.SENTENCES, E.SENTENCES)},
            "himhis": {"label": "Him or his?", "items": four("m", C.HIM_HIS, E.HIM_HIS)},
            "say": {"label": "How is it said?", "items": say_items}, "hear": {"label": "Which did you hear?", "items": hear}}


def font() -> str:
    out = HERE / "audio" / "font.woff2"
    subset.main([str(FONT), "--unicodes=U+0020,U+002E,U+060C,U+061F,U+0621-0652,U+0670,U+0671,U+2014,U+2026",
                 "--layout-features=*", "--flavor=woff2", f"--output-file={out}"])
    return base64.b64encode(out.read_bytes()).decode()


def main() -> None:
    asyncio.run(make({voice(t) for t in single_forms() + sentences()}))
    tbl = {}
    for key, m in table().items():
        tbl[key] = {"html": colour(m), "plain": plain(m), "say": say(m), "en": english(*key.split("|")), "a": clip(m)}
    who, waw, quiz = who_tab(), waw_tab(), decks()
    data = {"table": tbl, "decks": quiz, "doers": ["I", "you", "he", "she", "we", "you (several)", "they"],
            "receivers": C.RECEIVERS, "audio": audio}
    page = (HERE / "template.html").read_text()
    for slot, value in {"__WHO__": who, "__WAW__": waw, "__FONT__": font(),
                        "__DATA__": json.dumps(data, ensure_ascii=False).replace("</", "<\\/")}.items():
        page = page.replace(slot, value)
    (HERE / "index.html").write_text(page)
    print(f"index.html {len(page) / 1e6:.1f} MB, {len(audio)} clips, {sum(len(d['items']) for d in quiz.values())} quiz items")


if __name__ == "__main__":
    main()
