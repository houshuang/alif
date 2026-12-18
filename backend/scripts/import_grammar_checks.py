#!/usr/bin/env python3
"""Check and store authored grammar-check items (see app/services/grammar_checks.py).

Every token of an item must be a function word or a word the learner knows firmly,
so that only the grammar point decides the answer. Items with other words are
reported and skipped unless named in --keep (for words the resolver misreads).

    python3 scripts/import_grammar_checks.py ../research/grammar-checks-2026-12/items-v1.json --dry-run
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.services import grammar_checks as checks  # noqa: E402

FIRM_DAYS = 60.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--firm-days", type=float, default=FIRM_DAYS)
    ap.add_argument("--keep", default="", help="comma-separated item keys to store despite a flagged word")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    from scripts.generate_walk_episode import Verifier, load_vocabulary

    data = json.loads(Path(args.path).read_text(encoding="utf-8"))
    keep = {k for k in args.keep.split(",") if k}
    db = SessionLocal()
    try:
        firm, _ = load_vocabulary(db, firm_days=args.firm_days)
        verifier = Verifier(db, firm, [])
        accepted, flagged = [], 0
        for raw in data["items"]:
            problems = checks.validate_item(raw)
            if problems:
                raise SystemExit(f"{raw.get('key')}: {'; '.join(problems)}")
            checked = verifier.check(raw["arabic"], set())
            bad = [t for t in checked if t["status"] in ("unmapped", "outside")]
            if bad:
                flagged += 1
                detail = ", ".join(f"{t['surface']} ({t['status']}{' → ' + t['lemma_ar'] if t.get('lemma_ar') else ''})" for t in bad)
                print(f"{'KEEP' if raw['key'] in keep else 'SKIP'} {raw['key']}: {detail}")
                if raw["key"] not in keep:
                    continue
            accepted.append({**raw, "words": [
                {"surface": t["surface"], "lemma_id": t["lemma_id"], "status": t["status"]} for t in checked
            ]})
        print(f"{len(accepted)} of {len(data['items'])} items accepted, {flagged} flagged")
        if not args.dry_run:
            print(checks.import_items(db, accepted, batch=data.get("batch")))
    finally:
        db.close()


if __name__ == "__main__":
    main()
