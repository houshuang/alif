---
name: project_hear_first
description: "Hear first in reading review (LIVE 2026-12-04) — optional speaker toggle, audio before text, Reveal by tap; free Edge voice behind /api/tts/speak; how to read it out later"
metadata:
  node_type: memory
  type: project
  originSessionId: 80c7a0f7-d9ca-4b06-befd-95679e623192
  modified: 2026-12-04T10:09:06.203Z
---

Hear first went live on 2026-12-04 (PRs #392, #393; OTA update group 8c6e79da). Stian asked for it after understanding a slow fusha video by ear: the aim is to bring listening and reading closer together, not to drill listening. Stian chose: text hidden until he taps Reveal (not auto-reveal on audio end), with Replay available before and after.

**Why:** the north-star is known words; listening exposure is meant to strengthen recognition of words he already reads, and sound distinctions (أُ/أَ, emphatics).

**How to apply:**
- `audio_only` (2026-12-04, PR #394) marks a card answered or turned to its translation while the Arabic was hidden; with `comprehension='understood'` it means understood from audio alone. Readout: `backend/scripts/hear_first_report.py --since 2026-12-04` on the server.
- Hear-first presentations are tagged by the reading-timing exclusion `audio_first` in `SentenceReviewLog.reading_timing_json`. A readout (after a few hundred cards) compares red/yellow word rates on and off; there is no scheduling effect.
- Voice: Stian chose `ar-SA-ZariyahNeural` at −30% by ear (PR #396) over Gemini/OpenAI paid voices (~$0.002/sentence, more consistent case endings); comparison in `research/voice-comparison-2026-12-04/`. Gemini TTS speaks any instruction in the text: style only via a bracketed tag. Word-by-word reading drops case endings.
- `/api/tts/speak` serves the free Edge voice while ElevenLabs is off (`tts_request` logs carry `voice`). This also gave Listening Mode audio again.
- Voice quality check: `research/edge-voice-quality-2026-12-04/README.md` (98% in-word vowels, case endings dropped at commas).
- `eas` is not installed on the Mac; publish via the npx shim noted in [[feedback_ota_publish_worktree]].
