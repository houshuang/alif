#!/usr/bin/env python3
"""One-off: dictionary rows that made the resolver misread common words.

Found on 2026-12-20 while tracing what the mapping check still corrects
(research/analysis-2026-12-18-resolver-patterns.md, section 5):

- A bare form that is not the headword's letters, so the headword never finds
  its own row: نَباتِيّ stored under نبات (نَبَاتِيّ was then read as a form of نَبَّأَ),
  رَتَّبَ under رتبة, بَغْتَة under بغى, مُغْتاظ under راس.
- A stored "variant" spelling that is another entry's own word: جدتي on جَدّ
  "grandfather" (it is جَدَّة + my), مدرستي on مُدَرِّس, شباك on شَبَّ, راية on رَأْي.

Each row was reviewed by hand. Dry run by default; --apply writes. A row is
skipped when it is no longer as reviewed. Bare changes never merge rows: a
second entry with the same bare stays a separate entry, which the resolver
tells apart by the marks.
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
from app.services.sentence_validator import normalize_alef, strip_diacritics

# (lemma_id, reviewed headword, reviewed stored bare)
BARES: list[tuple[int, str, str]] = [
    (2371, "نَباتِيّ", "نبات"),
    (3092, "رَتَّبَ", "رتبة"),
    (3225, "بَغْتَة", "بغى"),
    (3237, "تَأَوَّهَ", "اوى"),
    (3701, "تَناقَشَ", "ناقش"),
    (2512, "أَحَسَّ", "حسس"),
    (2743, "أَطْعَمَ", "طعم"),
    (2941, "أَخْفَض", "خفض"),
    (3062, "أَسْهَمَ", "سهم"),
    (3201, "أَسْدَلَ", "سدل"),
    (2967, "أَثْناء", "ثني"),
    (4375, "مُتَباطِئ", "الطواف"),
    (4378, "مُغْتاظ", "راس"),
    (3588, "أَنْزَلَ", "نزل"),
]

# (lemma_id, reviewed headword, variant spelling to remove, the entry it belongs to)
VARIANTS: list[tuple[int, str, str, str]] = [
    (43, "جَدّ", "جدتي", "جَدّة"),
    (222, "مُدَرِّس", "مدرستي", "مَدْرَسَة"),
    (324, "أَكْل", "كلية", "كُلِّيَّة"),
    (616, "عِجْلٌ", "عجلة", "عَجَلَة"),
    (706, "أَبْجَدٌ", "أبجدية", "أَبْجَدِيَّة"),
    (717, "جِنْسٌ", "جنسي", "جِنْسِيّ"),
    (722, "عَلِمَ", "علمنة", "عَلْمَنَة"),
    (781, "مَارٌ", "أميرة", "أَمِيرَة"),
    (819, "قِرْمِزٌ", "قرمزي", "قِرْمِزِي"),
    (869, "فَرْشٌ", "فرشاة", "فُرْشاة"),
    (876, "شَبَّ", "شباك", "شُبَّاك"),
    (988, "بْنٌ", "بنة", "بِنَة"),
    (991, "شَمْعٌ", "شمعة", "شَمْعَة"),
    (1010, "زَانٌ", "زنك", "زِنْك"),
    (1260, "رَأْيٌ", "راية", "رَايَة"),
    (1268, "حَلَمَ", "حلمة", "حَلَمَة"),
    (1355, "شَرَطَ", "شرطي", "شُرْطِيّ"),
]


def _nfc(text: str | None) -> str:
    return unicodedata.normalize("NFC", text or "")


def _bare(text: str) -> str:
    return normalize_alef(strip_diacritics(text))


def plan(db) -> list[tuple[str, Lemma, str, str]]:
    out: list[tuple[str, Lemma, str, str]] = []
    for lemma_id, headword, old_bare in BARES:
        lemma = db.get(Lemma, lemma_id)
        if lemma is None or _nfc(lemma.lemma_ar) != _nfc(headword) or lemma.lemma_ar_bare != old_bare:
            print(f"SKIP bare {lemma_id} {headword}: not as reviewed")
            continue
        out.append(("bare", lemma, _bare(headword), f"bare {old_bare} → {_bare(headword)}"))
    for lemma_id, headword, spelling, owner in VARIANTS:
        lemma = db.get(Lemma, lemma_id)
        forms = lemma.forms_json if lemma is not None and isinstance(lemma.forms_json, dict) else {}
        keys = [k for k, v in forms.items()
                if k.startswith("variant_") and isinstance(v, str) and _bare(v) == _bare(spelling)]
        has_owner = (
            db.query(Lemma.lemma_id)
            .filter(Lemma.lemma_ar == owner, Lemma.canonical_lemma_id.is_(None),
                    Lemma.gates_completed_at.isnot(None), Lemma.lemma_id != lemma_id)
            .first()
        )
        if lemma is None or _nfc(lemma.lemma_ar) != _nfc(headword) or not keys or has_owner is None:
            print(f"SKIP variant {lemma_id} {headword} {spelling}: not as reviewed")
            continue
        out.append(("variant", lemma, ",".join(keys), f"variant {spelling} removed (it is {owner})"))
    return out


def apply(db, planned) -> None:
    for kind, lemma, value, _ in planned:
        if kind == "bare":
            lemma.lemma_ar_bare = value
        else:
            forms = dict(lemma.forms_json)
            for key in value.split(","):
                forms.pop(key, None)
            lemma.forms_json = forms
            flag_modified(lemma, "forms_json")
    log_activity(
        db, "manual_action",
        f"Repaired {len(planned)} dictionary rows that misdirected the resolver",
        detail={"script": "fix_resolver_data_2026_12_20.py",
                "rows": [[lemma.lemma_id, what] for _, lemma, _, what in planned]},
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
        for _, lemma, _, what in planned:
            print(f"{lemma.lemma_id} {lemma.lemma_ar}: {what}")
        print(f"{len(planned)} of {len(BARES) + len(VARIANTS)} rows to change")
        if args.apply and planned:
            apply(db, planned)
            print("applied")
    finally:
        db.close()


if __name__ == "__main__":
    main()
