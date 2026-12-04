"""Respell vowelled Arabic so the free Edge voice (Zariyah) says it the way the learner should hear it.

The voice reads tashkeel literally in some places and badly in others. Measured on 60 Easy
Listening sentences in both styles (gemini-4-neon blind comparison of each clip against its
text, 2026-12-04, research/listening-ladder-2026-12/voice-text/README.md): with the stored text,
89 of 120 clips differed from it; with these rules 25, almost all natural pausal endings.

- A word before a pause is said in pausal form, as a speaker would. The voice does this by
  itself only sometimes, so the text says it: final -u/-a/-i/-un/-in become sukun, -an stays.
- Pausal ة is written هْ: the voice reads ةْ as -at.
- A final shadda gets a sukun after it: alone it is read with -a (uhibbu, ẓilli).
- A pausal al- word gets no final mark at all: a sukun on it makes the voice restart the word
  with a glottal stop (irtafaʿa ʾath-thaman instead of irtafaʿa th-thaman).
- Final hamza words are left as written (هَادِئ without its vowel was read hādit).
- Tanwīn -an is moved after the alif (جِدّاً): written before it, جِدًّا was read jidannā.

Dropping the alif of al- or joining words, which fixes single junctions, garbled longer words
(al-mudīra → al-mīra) and is not used.
"""
from __future__ import annotations

import re

FINAL_VOWELS = "ٌٍَُِ"  # -un -in -a -u -i
TANWIN_AN = "ً"
SUKUN = "ْ"
SHADDA = "ّ"
HAMZA = set("ءأإؤئ")
PAUSE_MARKS = "،؛.؟!:,;?…–—"
ARABIC = re.compile("[\u0621-\u064a]")
_TAIL = re.compile("[^\u0621-\u0652\u0670\u0671\u067e\u0686\u06a4\u06af]+$")
_HEAD = re.compile("^[^\u0621-\u0652\u0670\u0671\u067e\u0686\u06a4\u06af]+")
# The article with its alif, alone or after وَ / فَ and بِ / كَ: ال + sukun, a doubled sun letter,
# a helping kasra (الِاجْتِمَاع), or a lām written without a mark (المَشْرُوع). وَالِدٌ is not one. لِلْ has no alif and behaves like any word.
_AL = re.compile("^(?:[وف]\u064e)?(?:[بك][\u064e\u0650])?ال(?:\u0652|\u0650ا|[\u0621-\u064a][\u064e\u064f\u0650]?\u0651|[\u0621-\u064a])")


def split_tail(token: str) -> tuple[str, str]:
    """Split trailing punctuation off a token."""
    match = _TAIL.search(token)
    return (token[: match.start()], match.group(0)) if match else (token, "")


def split_head(token: str) -> tuple[str, str]:
    """Split leading punctuation (« " ( …) off a token."""
    match = _HEAD.match(token)
    return (match.group(0), token[match.end():]) if match else ("", token)


def has_article(word: str) -> bool:
    """al- written with its alif, the case where a sukun makes the voice add a glottal stop."""
    return bool(_AL.match(split_head(word)[1]))


def _strip_final(word: str) -> str:
    while word and word[-1] in FINAL_VOWELS + TANWIN_AN + SUKUN:
        word = word[:-1]
    return word


def pausal(word: str) -> str:
    """One word as said before a pause (no surrounding punctuation)."""
    base = word.rstrip(SHADDA + FINAL_VOWELS + TANWIN_AN + SUKUN)
    if not base or base[-1] in HAMZA:
        return word  # the voice says these pausally as written; a sukun on ئ was read -ih
    if base.endswith("\u064bى") or base.endswith("ى\u064b"):
        return base.replace("\u064b", "\u064e")  # مَقْهًى: read maqhan unless written مَقْهَى
    if word in ("هُوَ", "هِيَ") or base[-1] in "وي" and (len(base) < 2 or base[-2] not in "\u064f\u0650"):
        return word  # consonantal و/ي (حُلْوٌ, هُوَ): with a sukun حُلْوْ was read ḥulū
    shadda = SHADDA in word[len(base):]
    if base.endswith("ة"):
        return base[:-1] + "ه" + SUKUN
    if has_article(word):
        return base + (SHADDA + SUKUN if shadda else "")
    if TANWIN_AN in word[-3:]:
        return word  # -an is kept (careful speech would say -ā; this voice and many speakers keep -an)
    if shadda:
        return base + SHADDA + SUKUN
    last = _strip_final(word)
    if last and last[-1] not in "اىوي" and last == base:
        return base + SUKUN
    return last


def fix_tanwin(text: str) -> str:
    return text.replace(TANWIN_AN + SHADDA + "ا", SHADDA + "ا" + TANWIN_AN).replace(TANWIN_AN + "ا", "ا" + TANWIN_AN)


def at_pause(index: int, tokens: list[str], tail: str) -> bool:
    """Last word, a pause mark after the word, or a following token that is only punctuation."""
    if index == len(tokens) - 1 or any(mark in tail for mark in PAUSE_MARKS):
        return True
    following = tokens[index + 1]
    return not ARABIC.search(following) and (any(m in following for m in PAUSE_MARKS) or index + 1 == len(tokens) - 1)


def for_voice(text: str) -> str:
    """A vowelled sentence as the voice should read it: pausal forms before pauses, tanwīn fixed."""
    tokens = text.split()
    out = []
    for i, token in enumerate(tokens):
        head, rest = split_head(token)
        word, tail = split_tail(rest)
        if word and at_pause(i, tokens, tail):
            word = pausal(word)
        out.append(head + word + tail)
    return fix_tanwin(" ".join(out))
