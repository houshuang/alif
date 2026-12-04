---
name: project-cap-churn-fix
description: "Sentence pool pinned at the 2,000 cap caused generate-then-discard (1,754 unshown retirements/14 d); Step 0 fix live 2026-12-01, readout due ~2026-12-08"
metadata:
  node_type: memory
  type: project
  originSessionId: 23cfc146-901c-4cb0-9279-90fdebcc40f3
  modified: 2026-12-01T17:02:48.931Z
---

On 2026-12-01 the sentence pool sat at the 2,000 safety cap. ~600 active sentences contained a `reading_support` word (never reviewable), and the last-reviewable-sentence guard in `update_material.py` Step 0 protected them, so Step 0 retired reviewable never-shown sentences and warm cache rewrote them (3,399 written / 636 shown / 1,754 retired unshown in 14 days; ~600–1,600 model calls a day). PR #386 (deployed via server git pull 2026-12-01, cron only) retires unshowable sentences first.

**Why:** Stian asked how the generation pipeline is doing; the waste costs Claude Max quota.

**How to apply:** Around 2026-12-08, re-measure: sentences retired unshown per day, LLM sentences created per day, active vs reviewable counts, due-word coverage (baseline: 768 due within 72 h, 499 at target, 136 below floor, 20 with zero). If generation does not fall toward review demand (18–100 sentence reviews a day), next lever is warm cache frequency (it runs near every batch end). Experiment-log entry "2026-12-01: Cap enforcement retires unshowable sentences first". Same session also shipped the offline reserve (#382, #383, OTA 2026-12-01). Related: [[project-generation-changes-nov-2026]].
