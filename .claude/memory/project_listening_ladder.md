---
name: project-listening-ladder
description: Easy Listening (Listening Ladder) — merged 2026-12-04 (PR #397), NOT yet deployed; deploy steps, first batch, readout plan
metadata:
  type: project
---

Easy Listening = pure-listening lane on own sentences (`listening_items`) from words with stability ≥30 d, difficulty model + Elo level targeting 80% understood by ear; length grows first, then speed (−30% → 0%). Scheduling-inert. Design: `research/listening-ladder-2026-12/README.md`. Follows [[project-hear-first]].

**Status 2026-12-04:** merged to main (#397), not deployed — Stian had not yet asked for a deploy.

**Deploy when asked:** backend deploy (migration `c2d3e4f5a6b7` auto-runs; back up DB first), then on the server `cd /opt/alif/backend && .venv/bin/python scripts/generate_listening_sentences.py --count 200` (Claude CLI, ~5 min, writes only `listening_items`), then the phone OTA (`scripts/publish-ios-update.sh`). No cron yet: top up with `--if-below 40` by hand or add it to the material cron once he uses it.

**Why:** Stian found understanding by ear a bigger step than expected and asked to "start easy and quickly expand complexity". Old Listening Mode used dense due-word reading sentences (only 23 of 1,960 were all-firm-word).

**How to apply:** readout after a few hundred `listening_reviews`: by-ear share per difficulty band (~80% target), theta over time, logistic refit of `DIFFICULTY_WEIGHTS` from the stored feature vectors.
