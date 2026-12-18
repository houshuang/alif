#!/usr/bin/env python3
"""Store what the learner underlined on a printed reading page.

Marks: F = known word, form not recognised; W = word or meaning not known;
S = came slowly; M = words known, sentence not understood. F opens a form-recovery
episode, the same as "unfamiliar form" on a review card. F, W and S leave a
`lookup_misses` row (source "page") as evidence; none of them opens a whole-word miss,
because another form of the word could then close it. M stays in the readings file.

    python3 scripts/log_page_findings.py ../research/easy-pages-2026-12/readings.json --dry-run
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402
from app.models import Lemma, LookupMiss, UserLemmaKnowledge  # noqa: E402
from app.services.canonical_resolution import resolve_canonical_lemma_id  # noqa: E402
from app.services.form_recovery_service import open_form_episode_from_reading  # noqa: E402
from app.services.sentence_validator import normalize_arabic  # noqa: E402

SOURCE = "page"
CAUSES = {"F": ["unfamiliar_form"], "W": ["unknown_meaning"], "S": ["retrieval_lapse"]}


def store_findings(db, findings: list[dict], read_at: datetime, commit: bool = True) -> list[str]:
    """Store one reading's findings; safe to repeat."""
    report = []
    stored_at = read_at.astimezone(timezone.utc).replace(tzinfo=None)
    for item in findings:
        mark, surface, sentence = item["mark"], item["surface"], item["sentence"]
        if mark == "M":
            continue
        if item.get("lemma_id") is None:
            report.append(f"{mark} {surface}: no entry in Alif")
            continue
        lemma_id = resolve_canonical_lemma_id(db, item["lemma_id"])
        lemma = db.get(Lemma, lemma_id)
        # The id is written by hand; the headword beside it catches a wrong one.
        if lemma is None or normalize_arabic(lemma.lemma_ar) != normalize_arabic(item["lemma_ar"]):
            raise SystemExit(f"{surface}: lemma {lemma_id} is not {item['lemma_ar']}")
        knowledge = db.query(UserLemmaKnowledge).filter_by(lemma_id=lemma_id).first()
        seen = db.query(LookupMiss.id).filter_by(
            source=SOURCE, lemma_id=lemma_id, surface=surface, sentence_ar=sentence
        ).first()
        if seen:
            report.append(f"{mark} {surface}: already stored")
            continue
        db.add(LookupMiss(
            created_at=stored_at, lemma_id=lemma_id, source=SOURCE, surface=surface,
            sentence_ar=sentence, causes_json=CAUSES[mark],
            knowledge_state=knowledge.knowledge_state if knowledge else None, opens_miss=False,
        ))
        opened = mark == "F" and knowledge is not None and open_form_episode_from_reading(
            knowledge, lemma, surface=surface, sentence_ar=sentence, source=SOURCE, now=read_at,
        )
        db.flush()
        report.append(f"{mark} {surface} ({lemma.lemma_ar}): stored{', form opened' if opened else ''}")
    if commit:
        db.commit()
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = json.loads(Path(args.path).read_text(encoding="utf-8"))
    db = SessionLocal()
    try:
        for reading in data["readings"]:
            print(reading["page"], reading["read_at"])
            for line in store_findings(
                db, reading["findings"], datetime.fromisoformat(reading["read_at"]), commit=not args.dry_run
            ):
                print("  ", line)
        if args.dry_run:
            db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    main()
