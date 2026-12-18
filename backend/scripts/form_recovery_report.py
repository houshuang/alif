#!/usr/bin/env python3
"""Open forms grouped by pattern; with --recount, credit correct readings that were skipped.

Until 2026-12-18 a correct reading of a strong, not-due word never reached the form
ledger. --recount replays the stored token evidence (dry run unless --apply).

    python3 scripts/form_recovery_report.py [--recount [--apply]]
"""
import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import Lemma, UserLemmaKnowledge, WordReviewEvidence  # noqa: E402
from app.services.form_patterns import PATTERN_LABELS, form_pattern  # noqa: E402
from app.services.form_recovery_service import (  # noqa: E402
    FORM_RECOVERY_KEY, open_form_recovery_episodes, recount_form_recovery,
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--recount", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    db = SessionLocal()
    try:
        rows = [
            (k, lemma) for k, lemma in db.query(UserLemmaKnowledge, Lemma)
            .join(Lemma, Lemma.lemma_id == UserLemmaKnowledge.lemma_id)
            .filter(UserLemmaKnowledge.variant_stats_json.isnot(None))
            if FORM_RECOVERY_KEY in (k.variant_stats_json or {})
        ]
        before = sum(len(open_form_recovery_episodes(k)) for k, _ in rows)
        if args.recount:
            added = 0
            for knowledge, lemma in rows:
                evidence = db.query(WordReviewEvidence).filter_by(
                    canonical_lemma_id=lemma.lemma_id, rating=3
                ).all()
                added += recount_form_recovery(knowledge, lemma, evidence)
            print(f"recount: {added} readings credited")
        groups = defaultdict(list)
        for knowledge, lemma in rows:
            for e in open_form_recovery_episodes(knowledge):
                groups[form_pattern(e["surface_form"], lemma)].append(
                    f"{e['surface_form']} ({lemma.lemma_ar}) {len(e['successes'])}/{e['required_successes']}"
                )
        print(f"open forms: {before} -> {sum(map(len, groups.values()))}")
        for pattern, label in PATTERN_LABELS.items():
            if groups[pattern]:
                print(f"\n{label}: {len(groups[pattern])}\n  " + "\n  ".join(sorted(groups[pattern])))
        if args.recount and args.apply:
            db.commit()
            print("\napplied")
        else:
            db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    main()
