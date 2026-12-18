"""Shortened (jussive) forms of weak verbs, built with their vowels.

A weak verb loses a letter in the jussive: the final weak letter drops
(يَنْسَى → لَمْ يَنْسَ, يَمْشِي → لَمْ يَمْشِ) or the middle long vowel shortens
(يَقُولُ → لَمْ يَقُلْ, يُرِيدُ → لَمْ يُرِدْ). The stored present never spells these,
so they are generated here from the vocalized present, one analysis per
person prefix, each with the vowels a reader would see.

The module only builds forms. Whether a form is offered for a token is the
resolver's decision; nothing here is a lookup key. Commands are not built:
the mechanical rule is right for Form I only (أَرَادَ gives أَرِدْ, not رِدْ), and
the stored ``imperative`` already covers them.

See research/weak-verb-resolution-2026-12/SPEC.md.
"""

from __future__ import annotations

from dataclasses import dataclass

FATHA, DAMMA, KASRA, SUKUN, SHADDA = "\u064e", "\u064f", "\u0650", "\u0652", "\u0651"
_SHORT_VOWELS = frozenset({FATHA, DAMMA, KASRA})
_MARKS = frozenset("\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652\u0670")
_HAMZAS = frozenset("ءأإؤئ")
# Long vowel letter → the short vowel it lengthens.
_HOMORGANIC = {"ا": FATHA, "ى": FATHA, "و": DAMMA, "ي": KASRA}
# Present prefixes: he / you-she / I / we. The spelling keeps the hamza of أ.
PREFIXES = ("ي", "ت", "أ", "ن")
# Verb forms whose active present prefix carries a damma (يُفَعِّلُ, يُفَاعِلُ, يُفْعِلُ).
_DAMMA_PREFIX_FORMS = frozenset({"II", "III", "IV", "Quadriliteral I"})

FAMILY_FINAL_WEAK = "final_weak"
FAMILY_MIDDLE_WEAK = "middle_weak"

Letters = list[tuple[str, frozenset[str]]]


@dataclass(frozen=True)
class ShortVerbForm:
    """One jussive form of one verb."""

    spelling: str  # fully vocalized, hamza kept: يَقُلْ, أَنْسَ
    family: str    # FAMILY_FINAL_WEAK or FAMILY_MIDDLE_WEAK
    prefix: str    # one of PREFIXES


@dataclass(frozen=True)
class ShortVerbResult:
    forms: tuple[ShortVerbForm, ...] = ()
    # Why nothing was built for a verb that looked weak; None when the verb
    # is simply not weak or forms were built.
    skipped: str | None = None


def _split(text: str) -> Letters:
    letters: list[tuple[str, set[str]]] = []
    for ch in text.strip():
        if ch in _MARKS:
            if letters:
                letters[-1][1].add(ch)
        elif ch == "\u0640" or ch.isspace():
            continue
        else:
            letters.append((ch, set()))
    return [(letter, frozenset(marks)) for letter, marks in letters]


_HAMZA_SEAT = {KASRA: "ئ", FATHA: "أ", DAMMA: "ؤ"}


def _join(letters: Letters) -> str:
    out = []
    for letter, marks in letters:
        out.append(letter)
        # Shadda before the vowel, the usual order.
        out.extend(sorted(marks, key=lambda m: (m != SHADDA, m)))
    return "".join(out)


def _is_long_vowel(letters: Letters, index: int) -> bool:
    """The letter at ``index`` only lengthens the vowel before it."""
    letter, marks = letters[index]
    if letter not in _HOMORGANIC or marks - {SUKUN}:
        return False
    if SUKUN in marks and letter in "وي":
        # وْ / يْ after a fatha is a diphthong (يَوْم), not a long vowel.
        previous = letters[index - 1][1] & _SHORT_VOWELS
        return previous == {_HOMORGANIC[letter]}
    previous = letters[index - 1][1] & _SHORT_VOWELS
    return not previous or previous == {_HOMORGANIC[letter]}


def _with_vowel(letter: tuple[str, frozenset[str]], vowel: str) -> tuple[str, frozenset[str]]:
    char, marks = letter
    return char, frozenset((marks - _SHORT_VOWELS - {SUKUN}) | {vowel})


def _prefixed(stem: Letters, prefix_marks: frozenset[str], family: str) -> tuple[ShortVerbForm, ...]:
    return tuple(
        ShortVerbForm(_join([(prefix, prefix_marks)] + stem), family, prefix)
        for prefix in PREFIXES
    )


def short_verb_forms(
    present: str | None,
    *,
    verb_form: str | None = None,
) -> ShortVerbResult:
    """Jussive forms of a weak verb from its vocalized 3ms present.

    ``verb_form`` (I–X as stored in ``forms_json``) is used only to refuse a
    stored present that is not the active one: وَجَدَ is stored with the
    passive يُوجَدُ, and its jussive must not be built from that.
    """
    if not present or not isinstance(present, str):
        return ShortVerbResult()
    letters = _split(present)
    if len(letters) < 3 or letters[0][0] != "ي":
        return ShortVerbResult()
    prefix_marks = letters[0][1]
    prefix_vowel = prefix_marks & _SHORT_VOWELS
    last_letter, last_marks = letters[-1]

    final_weak = last_letter in "يوى" and _is_long_vowel(letters, len(letters) - 1)
    middle_weak = (
        not final_weak
        and len(letters) >= 4
        and letters[-2][0] in "اوي"
        and _is_long_vowel(letters, len(letters) - 2)
    )
    if not (final_weak or middle_weak):
        return ShortVerbResult()

    if not prefix_vowel:
        return ShortVerbResult(skipped="present has no vowel on its prefix")
    if verb_form:
        expects_damma = verb_form in _DAMMA_PREFIX_FORMS
        if (prefix_vowel == {DAMMA}) != expects_damma:
            return ShortVerbResult(
                skipped=f"prefix vowel does not fit Form {verb_form} (a passive?)"
            )

    if final_weak:
        vowel = _HOMORGANIC[last_letter]
        stem = letters[1:-1]
        if not stem:
            return ShortVerbResult()
        stem[-1] = _with_vowel(stem[-1], vowel)
        return ShortVerbResult(_prefixed(stem, prefix_marks, FAMILY_FINAL_WEAK))

    if SHADDA in last_marks:
        # حَاجَّ / يُحَاجُّ: the ا is the pattern's, the verb is doubled.
        return ShortVerbResult(skipped="last letter is doubled")
    vowel = _HOMORGANIC[letters[-2][0]]
    if last_letter in _HAMZAS:
        # يَجِيءُ → يَجِئْ, يَشَاءُ → يَشَأْ, يَسُوءُ → يَسُؤْ: with the long vowel
        # gone the hamza sits on the seat of the short vowel before it.
        last_letter = _HAMZA_SEAT[vowel]
    stem = letters[1:-2]
    if not stem:
        return ShortVerbResult()
    stem[-1] = _with_vowel(stem[-1], vowel)
    stem.append((last_letter, frozenset({SUKUN})))
    return ShortVerbResult(_prefixed(stem, prefix_marks, FAMILY_MIDDLE_WEAK))
