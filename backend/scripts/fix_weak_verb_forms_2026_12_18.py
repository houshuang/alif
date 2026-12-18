#!/usr/bin/env python3
"""One-off: repair stored verb forms found wrong by the shortened-verb audit.

Source: research/weak-verb-resolution-2026-12/audit_generator.py (stored
presents that CAMeL contradicts) and a read of the stored commands. Each fix
was reviewed by hand against the headword: a Form II/III verb stored with a
Form I conjugation (غَطَّى يَغْطِي), a hollow verb conjugated on the wrong vowel
(بَاحَ يَبِيحُ for يَبُوحُ), a wrong or missing command, and three entries that are
not verbs.

Dry run by default; --apply writes. A row is skipped when its headword or its
stored present is no longer what was reviewed. Form keys not listed are kept.
"""

import argparse
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.orm.attributes import flag_modified

from app.database import SessionLocal
from app.models import Lemma
from app.services.activity_log import log_activity
from app.services.transliteration import transliterate_forms

PRESENT_KEYS = ("present", "present_3fp", "present_3mp", "imperative")
REMOVE = object()

# (lemma_id, reviewed headword, reviewed stored present or None, changes)
# In "forms", a value of REMOVE deletes the key.
FIXES: list[tuple[int, str, str | None, dict]] = [
    (3276, "بَاح", "يَبِيحُ", {"forms": {
        "present": "يَبُوحُ", "present_3fp": "يَبُحْنَ", "present_3mp": "يَبُوحُونَ",
        "masdar": "بَوْح", "passive_participle": "مَبُوح", "imperative": "بُحْ"}}),
    (3493, "غَطَّى", "يَغْطِي", {"forms": {
        "verb_form": "II", "present": "يُغَطِّي", "past_3fs": "غَطَّتْ", "past_3p": "غَطَّوْا",
        "past_1s": "غَطَّيْتُ", "past_3fp": "غَطَّيْنَ", "present_3fp": "يُغَطِّينَ",
        "present_3mp": "يُغَطُّونَ", "masdar": "تَغْطِيَة", "active_participle": "مُغَطٍّ",
        "passive_participle": "مُغَطًّى", "imperative": "غَطِّ"}}),
    (2670, "عانَى", "يَعَانِي", {"forms": {
        "verb_form": "III", "present": "يُعَانِي", "past_3fp": "عَانَيْنَ",
        "present_3fp": "يُعَانِينَ", "present_3mp": "يُعَانُونَ", "masdar": "مُعَانَاة",
        "active_participle": "مُعَانٍ", "passive_participle": "مُعَانًى"}}),
    (3280, "غَيَّم", "يَغِيمُ", {"forms": {
        "verb_form": "II", "present": "يُغَيِّمُ", "past_3fs": "غَيَّمَتْ", "past_3p": "غَيَّمُوا",
        "past_1s": "غَيَّمْتُ", "past_3fp": "غَيَّمْنَ", "present_3fp": "يُغَيِّمْنَ",
        "present_3mp": "يُغَيِّمُونَ", "masdar": "تَغْيِيم", "active_participle": "مُغَيِّم",
        "passive_participle": "مُغَيَّم", "imperative": "غَيِّمْ"}}),
    (2569, "أَصَابَ", "يُصِيبُ", {"forms": {"verb_form": "IV"}}),
    (399, "شاهَدَ", "يُشَاهِدُ", {"forms": {
        "present_3fp": "يُشَاهِدْنَ", "present_3mp": "يُشَاهِدُونَ",
        "passive_participle": "مُشَاهَد", "imperative": "شَاهِدْ"}}),
    (580, "آبَ", "يَؤُوبُ", {"forms": {"imperative": "أُبْ"}}),
    (1369, "غَارَ", "يَغَارُ", {"forms": {"imperative": "غَرْ"}}),
    (147, "بَاعَ", "يَبِيعُ", {"forms": {"imperative": "بِعْ"}}),
    (195, "زَارَ", "يَزُورُ", {"forms": {"imperative": "زُرْ"}}),
    (4855, "بَدَا", "يَبْدُو", {"forms": {"imperative": "اُبْدُ"}}),
    # A doubled verb stored with زَارَ's present; it then spelled لَمْ أَزُرْ.
    (873, "زَرَّ", "يَزُورُ", {"forms": {
        "present": "يَزُرُّ", "present_3mp": "يَزُرُّونَ", "present_3fp": "يَزْرُرْنَ",
        "imperative": "زُرَّ", "masdar": "زَرّ", "active_participle": "زَارّ"}}),
    # عَسَى has no present tense.
    (4776, "عَسَىٰ", "يَعْسُو", {"forms": {
        "present": REMOVE, "present_3fp": REMOVE, "present_3mp": REMOVE,
        "active_participle": REMOVE, "masdar": REMOVE}}),
    # "come on!": an interjection that was given the conjugation of هَيَّأَ.
    (3503, "هَيَّا", "يُهَيِّي", {"pos": "particle", "clear_forms": True}),
    # A junk row carrying كَانَ's present.
    (1145, "כאן", "يَكُونُ", {"clear_forms": True}),
    # "what they say", stored as a verb with قَالَ's forms: a variant of قَالَ.
    (4020, "مَايَقُولُونَ", "يَقُولُ", {"variant_of": (408, "قَالَ")}),
]


def _nfc(text: str | None) -> str | None:
    return unicodedata.normalize("NFC", text) if isinstance(text, str) else text


def plan(db) -> list[tuple[Lemma, dict, str]]:
    out = []
    for lemma_id, headword, present, changes in FIXES:
        lemma = db.get(Lemma, lemma_id)
        forms = lemma.forms_json if lemma is not None and isinstance(lemma.forms_json, dict) else {}
        if lemma is None or _nfc(lemma.lemma_ar) != _nfc(headword) or _nfc(forms.get("present")) != _nfc(present):
            print(f"SKIP {lemma_id} {headword}: not as reviewed "
                  f"({getattr(lemma, 'lemma_ar', None)}, present {forms.get('present')})")
            continue
        if "variant_of" in changes:
            target_id, target_headword = changes["variant_of"]
            target = db.get(Lemma, target_id)
            if target is None or target.lemma_ar != target_headword or target.canonical_lemma_id:
                print(f"SKIP {lemma_id} {headword}: {target_id} is not {target_headword}")
                continue
        described = []
        for key, value in (changes.get("forms") or {}).items():
            if value is REMOVE:
                if key in forms:
                    described.append(f"-{key}")
            elif forms.get(key) != value:
                described.append(f"{key}: {forms.get(key)} → {value}")
        if changes.get("clear_forms"):
            described.append("forms cleared")
        if changes.get("pos") and lemma.pos != changes["pos"]:
            described.append(f"pos: {lemma.pos} → {changes['pos']}")
        if "variant_of" in changes and lemma.canonical_lemma_id != changes["variant_of"][0]:
            described.append(f"variant of {changes['variant_of'][1]}")
        if described:
            out.append((lemma, changes, "; ".join(described)))
    return out


def apply(db, planned) -> None:
    for lemma, changes, _ in planned:
        if changes.get("clear_forms"):
            lemma.forms_json = None
            lemma.forms_translit_json = None
        elif changes.get("forms"):
            forms = dict(lemma.forms_json)
            for key, value in changes["forms"].items():
                if value is REMOVE:
                    forms.pop(key, None)
                else:
                    forms[key] = value
            lemma.forms_json = forms
            flag_modified(lemma, "forms_json")
            lemma.forms_translit_json = transliterate_forms(forms) or None
        if changes.get("pos"):
            lemma.pos = changes["pos"]
        if "variant_of" in changes:
            lemma.canonical_lemma_id = changes["variant_of"][0]
    log_activity(
        db, "manual_action",
        f"Repaired stored verb forms of {len(planned)} lemmas (shortened-verb audit)",
        detail={"script": "fix_weak_verb_forms_2026_12_18.py",
                "lemmas": {lemma.lemma_id: what for lemma, _, what in planned}},
        commit=False,
    )
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    db = SessionLocal()
    try:
        planned = plan(db)
        for lemma, _, what in planned:
            print(f"{lemma.lemma_id} {lemma.lemma_ar}: {what}")
        print(f"{len(planned)} of {len(FIXES)} lemmas to change")
        if args.apply and planned:
            apply(db, planned)
            print("applied")
    finally:
        db.close()


if __name__ == "__main__":
    main()
