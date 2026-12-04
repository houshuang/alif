"""Hear first readout: how often reading cards were heard first, answered from audio alone,
and understood from audio alone, compared with ordinary reading cards over the same days.

Tags come from SentenceReviewLog.reading_timing_json exclusions (see docs/review-modes.md
"Hear first"): `audio_first` = the card played before its Arabic was shown; `audio_only` =
answered, or turned to the translation, while the Arabic was still hidden.

Usage: python3 scripts/hear_first_report.py [--db data/alif.db] [--since 2026-12-04]
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict


def classify(timing) -> str:
    if isinstance(timing, str):
        try:
            timing = json.loads(timing)
        except ValueError:
            timing = None
    reasons = set((timing or {}).get("exclusions") or [])
    if "audio_only" in reasons:
        return "audio_only"
    if "audio_first" in reasons:
        return "heard_then_read"
    return "read_only"


def report(rows) -> dict:
    by_day: dict[str, Counter] = defaultdict(Counter)
    by_group: dict[str, Counter] = defaultdict(Counter)
    for day, comprehension, timing in rows:
        group = classify(timing)
        by_day[day][group] += 1
        by_group[group][comprehension] += 1
    return {"by_day": by_day, "by_group": by_group}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/alif.db")
    ap.add_argument("--since", default="2026-12-04")
    args = ap.parse_args()
    db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True, timeout=30)
    rows = db.execute(
        "SELECT substr(reviewed_at, 1, 10), comprehension, reading_timing_json FROM sentence_review_log "
        "WHERE review_mode = 'reading' AND reviewed_at >= ? ORDER BY reviewed_at",
        (args.since,),
    ).fetchall()
    out = report(rows)
    print("Cards per day (heard then read / answered from audio alone / read only):")
    for day, c in sorted(out["by_day"].items()):
        print(f"  {day}  {c['heard_then_read']:4d}  {c['audio_only']:4d}  {c['read_only']:4d}")
    print("\nComprehension by group:")
    for group in ("audio_only", "heard_then_read", "read_only"):
        c = out["by_group"].get(group, Counter())
        total = sum(c.values())
        if not total:
            continue
        parts = ", ".join(f"{k} {v} ({v / total:.0%})" for k, v in c.most_common())
        print(f"  {group:16s} {total:5d}: {parts}")


if __name__ == "__main__":
    main()
