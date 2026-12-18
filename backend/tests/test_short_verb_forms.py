"""Shortened forms of weak verbs: the generator and when the resolver offers them.

Cases come from production on 2026-12-18
(research/weak-verb-resolution-2026-12/SPEC.md): تَنْسَ "forget" was read as
تِنِس "tennis", يَقُلْ as قَلَّ "to be few". The look-alikes that were right
before must stay right. CAMeL is stubbed out, so the tests do not depend on
the analyser's database.
"""

from types import SimpleNamespace

import pytest

from app.services import sentence_validator as sv
from app.services.sentence_validator import (
    MATCH_LAYER_SHORT_VERB,
    LemmaMatchProvenance,
    build_lemma_lookup,
    lookup_lemma_id,
    map_tokens_to_lemmas,
    verb_target_inflections,
)
from app.services.short_verb_forms import short_verb_forms


def _spellings(present, verb_form=None):
    return [f.spelling for f in short_verb_forms(present, verb_form=verb_form).forms]


@pytest.mark.parametrize(
    "present, verb_form, expected",
    [
        ("يَنْسَى", "I", ["يَنْسَ", "تَنْسَ", "أَنْسَ", "نَنْسَ"]),
        ("يَمْشِي", "I", ["يَمْشِ", "تَمْشِ", "أَمْشِ", "نَمْشِ"]),
        ("يَدْعُو", "I", ["يَدْعُ", "تَدْعُ", "أَدْعُ", "نَدْعُ"]),
        ("يَرَى", "I", ["يَرَ", "تَرَ", "أَرَ", "نَرَ"]),
        ("يُعْطِي", "IV", ["يُعْطِ", "تُعْطِ", "أُعْطِ", "نُعْطِ"]),
        ("يَقُولُ", "I", ["يَقُلْ", "تَقُلْ", "أَقُلْ", "نَقُلْ"]),
        ("يَنَامُ", "I", ["يَنَمْ", "تَنَمْ", "أَنَمْ", "نَنَمْ"]),
        ("يُرِيدُ", "IV", ["يُرِدْ", "تُرِدْ", "أُرِدْ", "نُرِدْ"]),
        ("يَسْتَطِيعُ", "X", ["يَسْتَطِعْ", "تَسْتَطِعْ", "أَسْتَطِعْ", "نَسْتَطِعْ"]),
        # The long vowel's own short vowel is written out when the stored
        # present left it off.
        ("يَقول", "I", ["يَقُلْ", "تَقُلْ", "أَقُلْ", "نَقُلْ"]),
        # With the long vowel gone the hamza takes the short vowel's seat.
        ("يَجِيءُ", "I", ["يَجِئْ", "تَجِئْ", "أَجِئْ", "نَجِئْ"]),
        ("يَشَاءُ", "I", ["يَشَأْ", "تَشَأْ", "أَشَأْ", "نَشَأْ"]),
        ("يَسُوءُ", "I", ["يَسُؤْ", "تَسُؤْ", "أَسُؤْ", "نَسُؤْ"]),
    ],
)
def test_jussive_forms_carry_their_vowels(present, verb_form, expected):
    assert _spellings(present, verb_form) == expected


@pytest.mark.parametrize(
    "present, verb_form",
    [
        ("يَكْتُبُ", "I"),      # sound
        ("يُسَاعِدُ", "III"),    # the ا belongs to the pattern
        ("يُقَوِّلُ", "II"),      # the weak letter is doubled, not a long vowel
        ("يَوَدُّ", "I"),        # doubled
        ("يُحَاجُّ", "III"),     # doubled; looks middle-weak
        ("يُقَالُ", "I"),        # a passive stored as the present
    ],
)
def test_no_forms_for_verbs_the_rules_do_not_fit(present, verb_form):
    assert _spellings(present, verb_form) == []


def _lemma(lemma_id, lemma_ar, bare, pos="noun", forms=None):
    return SimpleNamespace(
        lemma_id=lemma_id, lemma_ar=lemma_ar, lemma_ar_bare=bare, pos=pos,
        forms_json=forms,
    )


def _verb(lemma_id, lemma_ar, bare, present, verb_form="I"):
    return _lemma(
        lemma_id, lemma_ar, bare, "verb",
        {"present": present, "verb_form": verb_form},
    )


NASIYA, TENNIS, QALA, QALLA, RADIYA, ARD, WAJADA, AJADA = range(1, 9)
BANA, IBN, AADA, WAADA, BAKA, TAHARRA, TAHARRAKA, NAHW, HAWA = range(9, 18)


@pytest.fixture
def lookup(monkeypatch):
    monkeypatch.setattr(sv, "_camel_disambiguate", lambda word, _lookup: None)
    monkeypatch.setattr(sv, "_camel_headword_match", lambda word, _lookup: None)
    monkeypatch.delenv("ALIF_SHORT_VERB_FORMS", raising=False)
    return build_lemma_lookup([
        _verb(NASIYA, "نَسِيَ", "نسي", "يَنْسَى"),
        _lemma(TENNIS, "تِنِس", "تنس"),
        _verb(QALA, "قَالَ", "قال", "يَقُولُ"),
        _verb(QALLA, "قَلَّ", "قل", "يَقِلُّ"),
        _verb(RADIYA, "رَضِيَ", "رضي", "يَرْضَى"),
        _lemma(ARD, "أَرْض", "أرض"),
        _verb(WAJADA, "وَجَدَ", "وجد", "يَجِدُ"),
        _verb(AJADA, "أَجَادَ", "أجاد", "يُجِيدُ", "IV"),
        _verb(BANA, "بَنَى", "بنى", "يَبْنِي"),
        _lemma(IBN, "اِبْن", "ابن"),
        _verb(AADA, "عَادَ", "عاد", "يَعُودُ"),
        _verb(WAADA, "وَعَدَ", "وعد", "يَعِدُ"),
        _verb(BAKA, "بَكَى", "بكى", "يَبْكِي"),
        _verb(TAHARRA, "تَحَرَّى", "تحرى", "يَتَحَرَّى", "V"),
        _verb(TAHARRAKA, "تَحَرَّكَ", "تحرك", "يَتَحَرَّكُ", "V"),
        _lemma(NAHW, "نَحْو", "نحو"),
        _verb(HAWA, "حَوَى", "حوى", "يَحْوِي"),
    ])


def _resolve(lookup, surface, preceding=None):
    provenance = LemmaMatchProvenance()
    lemma_id = lookup_lemma_id(surface, lookup, provenance, preceding=preceding)
    return lemma_id, provenance


@pytest.mark.parametrize(
    "preceding, surface, expected",
    [
        (None, "تَنْسَ", NASIYA),          # the vowels are not tennis's
        ("لَا", "تَنْسَ", NASIYA),
        ("لَمْ", "تنس", NASIYA),            # لم is followed only by a verb
        ("لَمْ", "يَقُلْ", QALA),
        ("فَلَمْ", "يَقُلِ", QALA),          # the kasra only joins to the next word
        ("لَمْ", "أَرْضَ", RADIYA),
        ("أَلَمْ", "أَرْضَ", RADIYA),
        ("لَمْ", "يَعُدْ", AADA),
        ("لَمْ", "يُجِدْ", AJADA),
        ("لَمْ", "تَبْكِ", BAKA),
        ("لَا", "تَنْسَهُ", NASIYA),
        ("لَا", "تنسَ", NASIYA),            # the particle and the ending together
        ("لَا", "تبكِ", BAKA),              # ت + بِكَ "with you" is no reason to skip it
    ],
)
def test_shortened_form_resolves_to_its_verb(lookup, preceding, surface, expected):
    lemma_id, provenance = _resolve(lookup, surface, preceding)
    assert lemma_id == expected
    assert not provenance.homograph_tie


@pytest.mark.parametrize(
    "preceding, surface, expected",
    [
        (None, "تِنِس", TENNIS),
        (None, "تنس", TENNIS),
        (None, "تنسَ", TENNIS),            # a noun can end in a bare fatha
        ("فِي", "تنس", TENNIS),
        ("لَمْ.", "تنس", TENNIS),           # the clause ended
        ("لما", "تنس", TENNIS),            # may be لِمَا "for what"
        (None, "يَقِلُّ", QALLA),
        ("لَمْ", "يَقِلَّ", QALLA),
        (None, "أَرْضَ", ARD),
        (None, "أَرْضٌ", ARD),
        ("الْأَبُ", "أَرْضَهُ", ARD),
        ("لَمْ", "يَجِدْ", WAJADA),         # أَجَادَ would be يُجِدْ
        ("لَمْ", "يَعِدْ", WAADA),
        ("فِي", "ابْنِ", IBN),              # not أَبْنِ "I build"
        ("مَعَ", "ابْنِهَا", IBN),
        (None, "يَتَحَرَّكُ", TAHARRAKA),    # not يَتَحَرَّ + كَ
        ("لَمْ", "يَتَحَرَّكْ", TAHARRAKA),
        (None, "نَحْوَ", NAHW),
        ("ذَهَبَ", "نحو", NAHW),
    ],
)
def test_look_alike_keeps_its_word_without_a_tie(lookup, preceding, surface, expected):
    lemma_id, provenance = _resolve(lookup, surface, preceding)
    assert lemma_id == expected
    assert not provenance.homograph_tie


@pytest.mark.parametrize(
    "preceding, surface, provisional, offered",
    [
        ("لا", "تنس", TENNIS, NASIYA),     # لا also negates nouns
        ("لم", "يقل", QALLA, QALA),        # both are verbs; nothing decides
        ("لم", "يعد", WAADA, AADA),
    ],
)
def test_undecided_form_is_a_tie_that_offers_the_verb(
    lookup, preceding, surface, provisional, offered
):
    lemma_id, provenance = _resolve(lookup, surface, preceding)
    assert lemma_id == provisional
    assert provenance.homograph_tie
    assert offered in provenance.tied_lemma_ids
    assert provisional not in provenance.tied_lemma_ids


def test_weak_evidence_does_not_turn_an_unknown_word_into_a_verb(lookup):
    assert _resolve(lookup, "تبك", "لا")[0] is None
    assert _resolve(lookup, "تبك")[0] is None


def test_selected_form_reports_its_layer_and_the_word_it_displaced(lookup):
    lemma_id, provenance = _resolve(lookup, "تَنْسَ")
    assert provenance.layer == MATCH_LAYER_SHORT_VERB
    assert TENNIS in provenance.alternatives
    assert not provenance.is_guess


def test_flag_off_restores_the_previous_answer(lookup, monkeypatch):
    monkeypatch.setenv("ALIF_SHORT_VERB_FORMS", "0")
    assert _resolve(lookup, "تَنْسَ")[0] == TENNIS
    lemma_id, provenance = _resolve(lookup, "يقل", "لم")
    assert lemma_id == QALLA and not provenance.homograph_tie


def test_sentence_mapping_passes_the_preceding_token(lookup):
    mappings = map_tokens_to_lemmas(["لَمْ", "يَقُلْ", "شَيْئًا"], lookup, 0, "")
    assert mappings[1].lemma_id == QALA


def test_target_check_knows_the_middle_weak_jussive():
    forms = verb_target_inflections("قال", {"present": "يَقُولُ", "verb_form": "I"})
    assert {"يقل", "تقل", "اقل", "نقل"} <= forms


def test_discover_reads_the_particle_before_a_word():
    from app.routers.discover import _preceding_in_context, _tokens_with_preceding

    assert list(_tokens_with_preceding("قَالَ لَا. تَنْسَ لَمْ يَقُلْ")) == [
        ("قَالَ", None),
        ("لَا", "قَالَ"),
        ("تَنْسَ", None),            # the full stop ended the clause
        ("لَمْ", "تَنْسَ"),
        ("يَقُلْ", "لَمْ"),
    ]
    assert _preceding_in_context("يقل", "لم يقل شيئا") == "لم"
    # Tapped word occurs twice: which one is unknown, so no particle is assumed.
    assert _preceding_in_context("يقل", "لم يقل ولن يقل") is None


def test_two_verbs_sharing_a_shortened_spelling_are_a_tie_until_marks_decide():
    appear = _verb(901, "بَدَا", "بدا", "يَبْدُو")
    show = _verb(902, "أَبْدَى", "أبدى", "يُبْدِي", "IV")
    lookup = build_lemma_lookup([appear, show])

    lemma_id, provenance = _resolve(lookup, "يبد", "لم")
    assert provenance.homograph_tie
    assert {lemma_id, *provenance.tied_lemma_ids} == {901, 902}

    lemma_id, provenance = _resolve(lookup, "يَبْدُ", "لَمْ")
    assert (lemma_id, provenance.homograph_tie) == (901, False)
