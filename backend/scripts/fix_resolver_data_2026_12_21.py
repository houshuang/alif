"""Two dictionary repairs left after scripts/fix_resolver_data_2026_12_20.py.

1. بَنِي "sons of" had no entry and matched بُنِّيّ "brown". It is the construct
   form of 1437 بَنِين and is stored there as a form; the token's marks then
   choose between the two.
2. 2658 صَيَّح carries the conjugation of 3275 صَاح (same gloss, same forms):
   one verb stored twice. 2658 becomes a variant of 3275 and its links and
   review history move there.

Dry run by default:
    python3 scripts/fix_resolver_data_2026_12_21.py
    python3 scripts/fix_resolver_data_2026_12_21.py --apply
"""
import argparse
import os
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm.attributes import flag_modified  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models import Lemma  # noqa: E402
from app.services.activity_log import log_activity  # noqa: E402
from app.services.variant_detection import mark_variants  # noqa: E402
from scripts.cleanup_lemma_variants import merge_variant  # noqa: E402

SONS_ID, SONS, SONS_CONSTRUCT = 1437, "بَنِين", "بَنِي"
DUPLICATE_ID, DUPLICATE = 2658, "صَيَّح"
KEPT_ID, KEPT = 3275, "صَاح"


def _is(lemma: Lemma | None, headword: str) -> bool:
    return lemma is not None and unicodedata.normalize(
        "NFC", lemma.lemma_ar
    ) == unicodedata.normalize("NFC", headword)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    db = SessionLocal()
    try:
        done: list[str] = []
        sons = db.get(Lemma, SONS_ID)
        forms = dict(sons.forms_json or {}) if _is(sons, SONS) else None
        if forms is None:
            print(f"SKIP {SONS_ID}: not as reviewed")
        elif forms.get("construct") == SONS_CONSTRUCT:
            print(f"{SONS_ID} {SONS}: construct form already stored")
        else:
            print(f"{SONS_ID} {SONS}: store construct form {SONS_CONSTRUCT}")
            if args.apply:
                forms["construct"] = SONS_CONSTRUCT
                sons.forms_json = forms
                flag_modified(sons, "forms_json")
                done.append(f"{SONS_ID} construct {SONS_CONSTRUCT}")

        duplicate, kept = db.get(Lemma, DUPLICATE_ID), db.get(Lemma, KEPT_ID)
        if not _is(duplicate, DUPLICATE) or not _is(kept, KEPT) or kept.canonical_lemma_id:
            print(f"SKIP {DUPLICATE_ID} → {KEPT_ID}: not as reviewed")
        elif duplicate.canonical_lemma_id == KEPT_ID:
            print(f"{DUPLICATE_ID} {DUPLICATE}: already a variant of {KEPT_ID}")
        else:
            print(f"{DUPLICATE_ID} {DUPLICATE}: merge into {KEPT_ID} {KEPT}")
            form_key = "variant_صيح"
            if args.apply:
                mark_variants(
                    db,
                    [(DUPLICATE_ID, KEPT_ID, "duplicate",
                      {"source": "fix_resolver_data_2026_12_21"})],
                )
            merge_variant(db, DUPLICATE_ID, KEPT_ID, form_key, dry_run=not args.apply)
            if args.apply:
                done.append(f"{DUPLICATE_ID} merged into {KEPT_ID}")

        if args.apply and done:
            log_activity(
                db, "manual_action",
                "Stored the construct form بَنِي and merged the duplicate verb صَيَّح into صَاح",
                detail={"script": "fix_resolver_data_2026_12_21.py", "rows": done},
                commit=False,
            )
            db.commit()
            print("applied")
    finally:
        db.close()


if __name__ == "__main__":
    main()
