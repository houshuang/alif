"""Markup, plain text, transliteration and voice input for the page."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.services.arabic_voice import for_voice  # noqa: E402

TAG = re.compile(r"\{([dr])\|([^}]*)\}")
MARKS = re.compile("[\u064b-\u0652\u0670]")

# The free voice swallows the second syllable of these unless the long ā is spelled out.
OVERRIDES = {"رَآنَا": "رَءَانَا", "رَآهَا": "رَءَاهَا"}


def vowelled(markup: str) -> str:
    return TAG.sub(r"\2", markup)


def plain(text: str) -> str:
    return MARKS.sub("", vowelled(text)).replace("اِ", "ا")


def voice(markup: str) -> str:
    # The voice sounds the silent alif of ـَوْا as ā (raʾawā for raʾaw), so it is left out.
    text = vowelled(markup).replace("\u064e\u0648\u0652\u0627", "\u064e\u0648\u0652")
    # These lone forms keep their final vowel: with a sukun the end was lost (zāratka → zārak).
    out = text if " " not in text and re.search("(?:^زَار|[^\u064e][هك])[\u064e\u064f\u0650]$", text) else for_voice(text)
    for old, new in OVERRIDES.items():
        out = out.replace(old, new)
    return out


CONS = dict(zip("بتثجحخدذرزسشصضطظعغفقكلمنهويءأإؤئة", "b t th j ḥ kh d dh r z s sh ṣ ḍ ṭ ẓ ʿ gh f q k l m n h w y ʾ ʾ ʾ ʾ ʾ t".split()))
FATHA, DAMMA, KASRA, SHADDA, SUKUN = "\u064e", "\u064f", "\u0650", "\u0651", "\u0652"


def say(markup: str) -> str:
    """Latin reading of one vowelled verb form; a final short vowel is bracketed (dropped at a pause)."""
    w = vowelled(markup)
    out, i = "", 0
    while i < len(w):
        ch = w[i]
        marks = ""
        j = i + 1
        while j < len(w) and MARKS.match(w[j]):
            marks += w[j]
            j += 1
        if ch == "ا":
            if out.endswith("a"):
                out = out[:-1] + "ā"
        elif ch == "آ":
            out += "ʾā"
        elif ch == "و" and not marks and out.endswith("u"):
            out = out[:-1] + "ū"
        elif ch == "ي" and not marks and out.endswith("i"):
            out = out[:-1] + "ī"
        else:
            out += CONS[ch] * (2 if SHADDA in marks else 1)
            out += "a" if FATHA in marks else "u" if DAMMA in marks else "i" if KASRA in marks else ""
        i = j
    if w.endswith("وْا"):
        return out
    return f"{out[:-1]}({out[-1]})" if w[-1] in FATHA + DAMMA + KASRA else out
