"""Group missed running forms by the pattern that makes them hard to read.

Deterministic and read-only: used to report which patterns are open and to choose
what reading pages should repeat. It has no scheduling effect.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.confusion_service import classify_surface_morphology, normalize_surface_form
from app.services.sentence_validator import sanitize_arabic_word, strip_diacritics, strip_tatweel

if TYPE_CHECKING:
    from app.models import Lemma

PATTERN_LABELS = {
    "shortened_weak_verb": "weak verb shortened after لم / لا (تنسَ, يأتِ, يحلْ)",
    "verb_with_pronoun": "verb with an attached pronoun (تعطيني)",
    "present_i_we": "present tense, I / we (أشاهد)",
    "present_you_she": "present tense, you / she (تصون)",
    "present_he_they": "present tense, he / they (ينفّذ)",
    "past_or_command": "past tense or command (احتفظوا, فضعه)",
    "plural": "plural (مناضد)",
    "other": "other form",
}

_DAMMA = "\u064f"
_OBJECT_PRONOUNS = ("هما", "كما", "ني", "نا", "ها", "هم", "هن", "كم", "كن", "ه", "ك")
_WEAK = set("ويىا")


def _letters(surface: str) -> str:
    cleaned, _ = sanitize_arabic_word(surface or "")
    return strip_tatweel(strip_diacritics(cleaned))


def _radicals(lemma: "Lemma") -> list[str]:
    root = getattr(lemma, "root", None)
    return [normalize_surface_form(r) or r for r in root.root.split(".")] if root else []


def _present_core(surface: str, lemma: "Lemma") -> str | None:
    """The verb from its present-tense prefix on, or None when it is not present."""
    core = _letters(surface)
    lemma_bare = normalize_surface_form(lemma.lemma_ar_bare or lemma.lemma_ar or "")
    for proclitics in ("وف", "سل"):
        if len(core) > 3 and core[0] in proclitics and not normalize_surface_form(core).startswith(lemma_bare):
            core = core[1:]
    if not core or core[0] not in "يتنأ":
        return None
    if normalize_surface_form(core[0]) != lemma_bare[:1]:
        return core
    if core[0] == "أ":
        # أُعْطِي (present) and أَعْطَى (past) differ only in the first vowel.
        marked = surface[surface.index("أ"):]
        return core if marked[1:2] == _DAMMA else None
    return core if core[1:2] == core[0] else None


def form_pattern(surface: str, lemma: "Lemma") -> str:
    if lemma.pos != "verb":
        morphology = classify_surface_morphology(surface, lemma) or {}
        return "plural" if "plural" in str(morphology.get("form_key")) else "other"
    core = _present_core(surface, lemma)
    radicals = _radicals(lemma)
    if core and len(radicals) == 3:
        first, second, third = radicals
        body = normalize_surface_form(core)[1:]
        hollow = second in _WEAK and body == first + third
        defective = third in _WEAK and body.endswith(second)
        if hollow or defective:
            return "shortened_weak_verb"
    letters = core or _letters(surface)
    for pronoun in _OBJECT_PRONOUNS:
        stem = letters[: -len(pronoun)]
        if letters.endswith(pronoun) and len(stem) >= 3 and not (
            radicals and pronoun in ("ه", "ك", "نا") and radicals[-1] == pronoun[0]
        ):
            if pronoun == "نا" and core is None:
                break  # شاهدنا: "we watched", not an object pronoun
            return "verb_with_pronoun"
    if core is None:
        return "past_or_command"
    return {"أ": "present_i_we", "ن": "present_i_we", "ت": "present_you_she"}.get(
        core[0], "present_he_they"
    )
