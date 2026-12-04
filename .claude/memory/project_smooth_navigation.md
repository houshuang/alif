---
name: project-smooth-navigation
description: "Navigation-lag fix (PR #390, OTA 2026-12-02) — memory-first offline store, offline reserve filled only in background; readout of card_shown perf timings due ~2026-12-09"
metadata:
  node_type: memory
  type: project
  originSessionId: 7a913b05-2df7-44ba-8d9f-7838a6ccfedf
  modified: 2026-12-02T09:00:52.517Z
---

Stian reported on 2026-12-02 that the app felt sluggish: word taps needed 2–3 presses and card changes lagged. The cause was the 30-card offline reserve (#382), which downloaded in bursts during practice, combined with megabyte single-value AsyncStorage caches. PR #390 fixed it and was published as an iOS OTA on 2026-12-02 (update group 02585497…). The web/Metro deploy was not done.

Stian's decision: offline must cost nothing during practice. Of the options offered he chose **option B**: keep an automatic reserve, but fill it only when the app goes to the background. "Download for Offline" queues are pinned for up to 7 days.

**Why:** smooth navigation is the absolute priority; offline is rarely used.

**How to apply:** around 2026-12-09, read `card_shown.detail.perf.transition_ms` and `perf.lookup_ms` from the interactions logs on prod, and ask Stian whether the lag is gone. Never add downloads or large storage writes back into the practice path. Follow-ups are in IDEAS.md (Offline Architecture): payload trim, timing from touch timestamp, and the 2–2.5 s prefetch build. See also [[feedback-ota-publish-worktree]].
