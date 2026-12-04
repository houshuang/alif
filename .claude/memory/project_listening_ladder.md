---
name: project-listening-ladder
description: Easy Listening (Listening Ladder) — LIVE 2026-12-04 as the Listen tab (PRs #397–#399); supply top-up, too_hard outcome, readout plan
metadata:
  type: project
---

Easy Listening = pure-listening lane on own sentences (`listening_items`) from words with stability ≥30 d, difficulty model + Elo level targeting 80% understood by ear; length grows first, then speed (−30% → 0%). Scheduling-inert. Design: `research/listening-ladder-2026-12/README.md`. Follows [[project-hear-first]].

**Status 2026-12-04:** LIVE (backend + OTA). Listen tab replaced Dialect in the tab bar (Dialect → More). 180 sentences from the first batch, ~34 near the starting level. Buttons follow reading review; word tap opens WordInfoCard. Stian's rules: "Had it" = understood by ear, even after checking text, never just from reading; `too_hard` (not understood even reading) retires the sentence and leaves theta alone.

**Supply:** no cron yet. When he climbs, run on the server `cd /opt/alif/backend && PYTHONPATH=/opt/limbic .venv/bin/python scripts/generate_listening_sentences.py --count 120 --if-below 40`; consider adding it to the material cron once usage is steady.

**Why:** Stian found understanding by ear a bigger step than expected and asked to "start easy and quickly expand complexity". Old Listening Mode used dense due-word reading sentences (only 23 of 1,960 were all-firm-word).

**How to apply:** readout after a few hundred `listening_reviews`: by-ear share per difficulty band (~80% target), theta over time, logistic refit of `DIFFICULTY_WEIGHTS` from the stored feature vectors.
