---
name: project-listening-ladder
description: Easy Listening (Listening Ladder) — LIVE 2026-12-04 as the Listen tab (PRs #397–#399); supply top-up, too_hard outcome, readout plan
metadata:
  type: project
---

Easy Listening = pure-listening lane on own sentences (`listening_items`) from words with stability ≥30 d, difficulty model + Elo level targeting 80% understood by ear; length grows first, then speed (−30% → 0%). Scheduling-inert. Design: `research/listening-ladder-2026-12/README.md`. Follows [[project-hear-first]].

**Status 2026-12-04:** LIVE (backend + OTA). Listen tab replaced Dialect in the tab bar (Dialect → More). 180 sentences from the first batch, ~34 near the starting level. Buttons follow reading review; word tap opens WordInfoCard. Stian's rules: "Had it" = understood by ear, even after checking text, never just from reading; `too_hard` (not understood even reading) retires the sentence and leaves theta alone.

**Supply (automatic since 2026-12-04, PR #400):** the 3-hourly material cron runs the generator with `--if-used-days 3 --if-below 40 --count 80` — writes only while he uses it. Batches include 2-word sentences. Cards come in groups of five: 0.8/0.92/0.8/0.6/0.8 (`SLOT_TARGETS`) for a calibration curve.

**Two styles (2026-12-04, #401/#402):** cards alternate `full` / `spoken` (case endings dropped on content words; verb person endings like -tu kept, -an kept). `spoken` feature weight 0 until refit; readout = by-ear share by style at matched difficulty. Repeats of just-answered cards fixed client-side.

**Voice text (2026-12-04, PR #404):** the Edge voice said something other than the text on 89/120 sampled clips; `app/services/arabic_voice.py` respells what it gets (pausal last word, ة→هْ, shadda+sukun, bare pausal al- word, tanwīn after alif) → 25/120, mostly natural pauses. "spoken" style therefore keeps endings on al- words and before al- (voice can't drop them without a glottal stop). Joining words / dropping the alif / ٱ all tested and rejected (garbles). Re-measure any voice or rule change with `research/listening-ladder-2026-12/voice-text/harness.py` (gemini-4-neon judge, stable across runs). Hear first's free-voice sentences get the same pausal rules. Validated same day (PR #405): fresh 60 sentences old→new 88→15 (neon) / 88→14 (gemini-4-argon, second judge); Hear first reading sentences 57/60→16–24; Fable review fixes (X-of-Y ة = -at, -āt plurals, نَسِيتُ, مَقْهًى, وَالِدٌ). Left: glottal stop on mid-sentence waṣl verbs/masdars (اخْتَارَ), a few garbled words — voice limits. Harness needs GEMINI_KEY from repo-root .env when ALIF_BACKEND points at a worktree.

**Phonology page:** https://arabic-sound-joins.pages.dev (source `research/listening-phonology-2026-12/`, Cloudflare Pages project `arabic-sound-joins`). Built from `content.py` by `build.py`; rebuild + redeploy steps in its README.

**First-day readout (2026-12-05):** 60 reviews on 12-04 (old voice text): level 0.37→1.45. Corrected same day: inflected verbs did NOT predict misses (+0.07 vs prediction); misses were partly old-voice tanwīn faults, main pattern was warm-up. No verb feature until data with new text + tapped words. `research/listening-ladder-2026-12/readout-2026-12-05.md`; handoff `SESSION-HANDOFF-20261205-easy-listening.md`.
**Other voices (2026-12-05, PR #406):** all 32 Edge Arabic voices + OpenAI onyx/coral + Gemini TTS judged on 60 fresh sentences: Zariyah stays best (14/11 of 120); Fatima, Noura, Fahed (male) close; paid voices worse (keep endings in no-endings style; Gemini speaks its tag). No prod change. Samples for Stian at https://arabic-sound-joins.pages.dev/voices/ (Cloudflare account is at its Pages project limit; `pages project create` in wrangler 4.171 silently deploys a Worker instead). Open question to Stian: rotate 2–3 voices for variety?
**Tapping words (2026-12-05 advice):** in Easy Listening tap words not caught by ear (inert, stored in `missed_lemma_ids_json`); in reading review keep marking by reading (those marks move FSRS).

**Known model floor:** with hand-set bias −1.0, even a 2-word sentence predicts only ~76% at theta 0.64, so the "easy" slot cannot reach 92% at a low level. Expect the refit (after ~300 reviews) to move the bias; don't hand-tune it from a handful of answers.

**Why:** Stian found understanding by ear a bigger step than expected and asked to "start easy and quickly expand complexity". Old Listening Mode used dense due-word reading sentences (only 23 of 1,960 were all-firm-word).

**How to apply:** readout after a few hundred `listening_reviews`: by-ear share per difficulty band (~80% target), theta over time, logistic refit of `DIFFICULTY_WEIGHTS` from the stored feature vectors.
- **Odd sound (PR #407, LIVE 2026-12-05):** flag in Easy Listening after Show Arabic → `listening_reviews.odd_sound`; run `scripts/check_odd_sounds.py` on prod (two Gemini judges + Fatima reference; verdict standard/variant/error/judges_disagree in `odd_sound_check_json`). First cases: Zariyah's ظ is sometimes Hijazi [zˤ] (a variant), her غ is lightly articulated (a variant), neither is an error.
- **Voice (PR #408, LIVE 2026-12-05):** Easy Listening (both styles) + Hear first sentences = Arabic Knight on eleven_v4 via `ALIF_LISTENING_VOICE=eleven_v4` in /opt/alif/.env; free voice when ElevenLabs refuses (1 h pause). Learner chose v4 by ear despite added endings in no-endings style; may buy more credits if it's great. Credits are tight (see [[feedback-elevenlabs-credits]]). Remove the env line to go back to free.
