#!/usr/bin/env python3
"""What the mapping check still has to correct in the resolver's answers.

Reads `mapping_corrections_*.jsonl` (written by `apply_corrections`), resolves
each corrected token again with the current resolver, and groups the tokens it
still gets wrong by (resolver's word → corrected word). A pair that keeps
recurring is a resolver pattern worth fixing, as لَمْ + shortened verb was
(2026-12-18). Read-only; no model calls.

The log keeps the first 80 characters of a sentence, so corrections beyond
them are counted as "outside the stored preview".

Usage:
    PYTHONPATH=. python scripts/resolver_correction_report.py [--days 7] [--top 30]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("ALIF_SKIP_MIGRATIONS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Lemma  # noqa: E402
from app.services.sentence_validator import (  # noqa: E402
    LemmaMatchProvenance,
    build_comprehensive_lemma_lookup,
    lookup_lemma_id,
    normalize_alef,
    strip_diacritics,
    tokenize_display,
)


def _bare(text: str | None) -> str:
    return normalize_alef(strip_diacritics(text or "")).strip()


def read_corrections(days: int, log_dir: Path | None = None):
    """(sentence preview, position, corrected bare lemma, gloss) per applied correction."""
    cutoff = datetime.now() - timedelta(days=days)
    for path in sorted((log_dir or settings.log_dir).glob("mapping_corrections_*.jsonl")):
        try:
            if datetime.strptime(path.stem.split("_")[-1], "%Y-%m-%d") < cutoff:
                continue
        except ValueError:
            continue
        with open(path) as handle:
            for line in handle:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                failed = entry.get("failure_reasons") or {}
                for correction in entry.get("corrections") or []:
                    position = correction.get("position")
                    if not isinstance(position, int) or str(position) in failed:
                        continue
                    yield (entry.get("sentence_preview") or "", position,
                           _bare(correction.get("correct_lemma_ar")),
                           correction.get("correct_gloss") or "")


def classify(corrections, lookup, lemma_bare: dict[int, str]) -> tuple[Counter, dict]:
    """Outcome counts, and the still-wrong tokens grouped by (resolved, corrected)."""
    outcomes: Counter = Counter()
    pairs: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for preview, position, wanted, gloss in corrections:
        tokens = tokenize_display(preview)
        # The last token of an 80-character preview may be cut short.
        if position >= len(tokens) - (1 if len(preview) >= 80 else 0):
            outcomes["outside the stored preview"] += 1
            continue
        provenance = LemmaMatchProvenance()
        found = lookup_lemma_id(
            tokens[position], lookup, provenance,
            preceding=tokens[position - 1] if position else None,
        )
        resolved = lemma_bare.get(found, "") if found else ""
        if resolved == wanted:
            outcomes["resolver now agrees"] += 1
            continue
        if provenance.homograph_tie and wanted in {
            lemma_bare.get(lemma_id, "") for lemma_id in provenance.tied_lemma_ids
        }:
            outcomes["resolver offers it in a tie"] += 1
            continue
        outcomes["still corrected"] += 1
        pairs[(resolved or "(no match)", wanted)].append((tokens[position], gloss))
    return outcomes, pairs


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--top", type=int, default=30)
    args = parser.parse_args()

    db = SessionLocal()
    try:
        lookup = build_comprehensive_lemma_lookup(db)
        lemma_bare = {lid: _bare(bare) for lid, bare in db.query(Lemma.lemma_id, Lemma.lemma_ar_bare)}
    finally:
        db.close()
    outcomes, pairs = classify(read_corrections(args.days), lookup, lemma_bare)
    total = sum(outcomes.values())
    print(f"{total} applied corrections in the last {args.days} days")
    for name, count in outcomes.most_common():
        print(f"  {count:5}  {name}")
    print(f"\nStill corrected, by (resolver's word → corrected word), top {args.top}:")
    ranked = sorted(pairs.items(), key=lambda item: -len(item[1]))
    for (resolved, wanted), tokens in ranked[: args.top]:
        surfaces = ", ".join(dict.fromkeys(surface for surface, _ in tokens[:4]))
        print(f"  {len(tokens):4}  {resolved} → {wanted} ({tokens[0][1][:30]}): {surfaces}")


if __name__ == "__main__":
    main()
