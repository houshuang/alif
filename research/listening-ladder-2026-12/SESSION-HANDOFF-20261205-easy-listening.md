# Session handoff: Easy Listening, Hear first and the free voice (2026-12-05)

Record of every user message, verbatim: `SESSION-HANDOFF-20261205-easy-listening.record.md` (same
folder). Transcript: session `80c7a0f7-d9ca-4b06-befd-95679e623192`; look up a moment with
`python3 ~/src/limbic/skills/session-handoff/scripts/handoff_extract.py 80c7a0f7-d9ca-4b06-befd-95679e623192 --at "<local time>"`.

## Front page

**Goal in Stian's words.** He understood a slow fusha video by ear (milestone, 2026-12-03) and
wants listening brought closer to reading. "There is a larger step to understand than i had
expected, but … if i get good at this, it will be an extremely important gateway to understanding
of longer texts" (12-04 12:32). Pure listening on short sentences of very well-known words, kept
in the zone of proximal development: "better to start easy and quickly expand complexity than to
start with too difficult" (12:37). Audio quality is critical: "this is super important since it's
my main source of audio input" (14:57).

**Where things stand (all merged to main and deployed; backend restarted, OTA published):**
- **Hear first** (PRs #392–#396): an optional speaker toggle in reading review. Audio plays first,
  he taps Reveal, and Replay works before and after. `audio_only` tracks cards answered from audio
  alone. The free voice is Edge `ar-SA-ZariyahNeural` at −30%, chosen by ear ("I tihnk B", 12:22).
- **Easy Listening** (PRs #397–#402): the Listen tab, on its own sentences of firm words
  (stability ≥30 d). It has a difficulty model, an Elo-style level targeting 80% understood by ear,
  cards in groups of five at varied targets, two styles (full / no endings), automatic supply only
  while he uses it, and a too-hard outcome. It is scheduling-inert.
- **Voice text respelling** (PRs #404, #405): `backend/app/services/arabic_voice.py`. Validated
  on fresh sentences with two judges: old text 88/120 clips flagged, new text 15 (gemini-4-neon)
  and 14 (gemini-4-argon). Hear first's reading sentences went from 57/60 to 16–24. Claude Fable
  reviewed the rules, and its fixes are in.
- **Phonology reference page:** https://arabic-sound-joins.pages.dev (source
  `research/listening-phonology-2026-12/`), reviewed by Fable and Neon, with audio matching the
  transliterations.
- **First-day readout** (`readout-2026-12-05.md`): 60 reviews, all with the *old* voice text.
  His level rose from 0.37 to 1.45, and the last 30 cards scored 0.77 on longer sentences than the
  first 30 (0.53). Misses are short sentences of well-known words, mostly conjugated verbs and
  pronoun endings. That matches what he said on 12-05.

**Next concrete steps:**
1. **More voices** (he asked on 12-05: "worth doing more voices too"). Run the voice-text harness
   over other voices on the same sentence sets. Details under Open threads.
2. **Conjugation-aware difficulty:** add verb-morphology features (and possibly a conjugation lane).
   Refit `DIFFICULTY_WEIGHTS` after about 300 reviews with the new voice text.
3. Later readouts (Hear first and Easy Listening) once enough data exists.

**What he is waiting for:** nothing blocking. He is using Easy Listening ("i find it really
enjoyable and i can do many quickly", 12-05 11:45) and wants the voice work continued.

## Stian's instructions and preferences (verbatim, still in force)

- 12-04 10:57 (Hear first) "i should have to click to see the text to give me some time to think.
  maybe the screen has a "replay" and a "reveal" button so i can try to listen twice etc. and i
  should still be able to replay after showing hte text."
- 12-04 11:31 "we should also keep track somehow of when i get "understoond all" directly from
  audio … maybe we should have "show translation" directly form audio" (done: `audio_only`, and
  Translation available before reveal).
- 12-04 11:45 "having connected speech is useful for me transitioning to authentic speech later,
  but it makes the beginning very difficult. i'd love something much slower and clearer."
- 12-04 12:37 "track various features of the sentences to come up with a listening difficulty
  metric - including num of words, num of syllables, knowledge of words, but also special forms
  etc, so that we can keep it in the zpd … better to start easy and quickly expand complexity".
- 12-04 13:21 "make the three buttons across the bottom … different colors etc, try to make it
  match more the other view. and clicking a word should show the missed word card etc, try to
  reuse as much as posible of the sentence reading components."
- 12-04 13:34 "i will not mark had it if i get it by reading arabic but not by listening because
  this is to test listening, not to test understanding. maybe we still need a small "too
  difficult" button for a sentence that was too difficult even when reading". This supersedes his
  13:21 wish to say "got it from audio" after showing the Arabic. "Had it" means understood by ear.
- 12-04 13:33 "move easy listening to the bottom tab bar. we can hide dialect under ... for now"
- 12-04 13:55 "lets make it automatic, but onyl dependent on whether i use it" and "maybe we
  should have a bit of variety of difficulty to measure where my ideal level is?"
- 12-04 14:17 "clicking translate should also show arabic." and a question about endings in real
  speech: answered with a mixed full / no-endings style.
- 12-04 14:57 "feel free to test more variants if there are any, this is super important since
  it's my main source of audio input"
- 12-05 11:45 "it's obvious that i have a lot of improvement potential even with very well known
  words becuase i'm not used to hearing the conjugations, the way it's actually pronounced etc, but
  i will prboably improve rapidly here. worth doing more voices too"

Standing rules from CLAUDE.md that bit this session:
- Never publish to Claude Artifacts; use Cloudflare Pages for URLs.
- Headline-only UI.
- Branch prefix sh/, and no test plans in PR bodies.
- Self-review and merge without asking; deploy only from main.
- Stian does not speak Arabic well enough to judge it. Don't ask him to rule on Arabic; use model
  judges and measure.

## Decisions and reasons (including rejected options)

- **Voice: Zariyah −30%, chosen by ear** over Hamed −35%, Gemini 3.8 Flash TTS and OpenAI
  gpt-4o-mini-tts. The paid voices (≈ $0.002 a sentence) keep case endings more consistently.
  Gemini TTS speaks any instruction in the text, so it needs a bracketed style tag.
  (`research/voice-comparison-2026-12-04/README.md`)
- **Word-by-word reading: rejected.** Each word comes out in pausal form, so case endings vanish.
- **Connected speech (taqlīdi l-qird, lin-nādil) is correct fusha, not dialect.** Explained to him
  at 11:45.
- **"Had it" = understood by ear only.** `too_hard` retires the sentence and leaves the level alone.
- **Two styles.** Cards alternate per item and hearing (`card_style`). The no-endings style keeps
  -an, verb person endings (-tu/-ta/-ti after sukun or ī), -ka/-ki, final shadda and the feminine
  plural -na. It also keeps endings on al- words and on a word before al-, because the voice cannot
  drop them without restarting the al- word with a glottal stop. So "no endings" is "no endings
  except on definite words and before al-".
- **Respelling rules** (`arabic_voice.py`; evidence in `voice-text/README.md`):
  - The word before a pause is pausal. ة becomes هْ (ةْ is read -at). A final shadda gets a sukun
    (otherwise it is read with -a).
  - A pausal al- word gets no final mark (a sukun triggers ʾal-).
  - Tanwīn goes after the alif (جِدّاً; جِدًّا was read "jidannā"). ًى becomes َى at a pause.
  - Hamza-final words and consonantal و/ي stay as written.
  - In the no-endings style, ة in X of Y becomes ةْ (said -at) and indefinite ة becomes هْ.
- **Rejected workarounds** (each fixed one junction but garbled others):
  - joining words across al- (al-mudīra came out as "al-mīra");
  - dropping the alif of al- (heard as "la-");
  - ٱ alef wasla (loses the doubling, "ad-dars" became "dīr");
  - ٱ + sun letter;
  - dropping the alif of waṣl verbs (ثُمَّ نْتَظَرْنَا came out "nataẓarnā").

  Only three phonology-page examples carry explicit per-example voice overrides.
- **Sentence-final -tu/-ki:** the voice says them pausally however they're written ("dhahabt",
  "ʿalayk"). Not changed.
- **The phonology page** has its own respelling in `build.py` (`voice_text`) with three
  per-example overrides. It's deployed to Cloudflare Pages project `arabic-sound-joins`
  (redeploy: README in that folder).

## Working understanding (unconfirmed)

- **No missed words recorded:** none of the 60 reviews has a missed word. The client sends them
  when words are tapped, so he probably marks whole sentences only. Not checked with him.
- **No-endings scored higher** (0.80 vs 0.60), but it was confounded: those cards came at the end
  of the session, with the old text. No conclusion.
- **The model under-predicts once he warms up.** The hand-set bias is −1.0. Wait for the refit;
  don't hand-tune from a few answers.
- **Remaining voice faults** in about 15 of 120 clips:
  - natural mid-sentence pauses;
  - a glottal stop on mid-sentence waṣl verbs and verbal nouns (اخْتَارَ، اجْتِمَاعاً);
  - بِجَانِبِ الْبَاب heard as "bijānib ʾal-bāb";
  - single garbles (عَمّ said as "ʿām").

  The judges are AI models, not native listeners, but two different models agree.
- **Quran-style TTS:** none is public. ClArTTS-trained models (MBZUAI ArTST
  `speecht5_tts_clartts_ar`, a Spark-TTS fine-tune, an F5-TTS MSA fine-tune) need local
  install / GPU. Not tested.

## Open threads

1. **More voices (Stian, 12-05).** Use the harness in `research/listening-ladder-2026-12/voice-text/`:
   - Add a voice option to `harness.py`; its `clip()` hard-codes Zariyah via edge_tts.
   - Run the `old` and `prod` variants on `items.json`, `holdout.json` and `reading.json` with
     both judges.
   - Candidates:
     - other Edge Arabic voices: `ar-SA-HamedNeural` and others, listed with
       `edge-tts --list-voices | grep ar-`;
     - Gemini `gemini-3.8-flash-tts` with a bracketed teacher tag;
     - OpenAI `gpt-4o-mini-tts`;
     - optionally ClArTTS models.
   - The respelling rules are Zariyah-specific. Each voice needs its own measurement, possibly
     with no respelling at all.
   - Stian chooses by ear in the end: put a few sample clips somewhere he can play them.
   - Paid voices cost about $0.002 a sentence. The standing model-testing cap is $30 a thread.
2. **Conjugation-aware difficulty and possibly a conjugation lane.** Ideas in
   `readout-2026-12-05.md`. Needs a design decision with Stian before a build.
3. **Readouts later:**
   - Easy Listening after about 300 reviews with the new text: by-ear share per band, style at
     matched difficulty, refit.
   - Hear first: `backend/scripts/hear_first_report.py --since 2026-12-04` on the server.
4. **Supply:** cron phase 6 in `deploy/alif-update-material.sh` runs
   `generate_listening_sentences.py --if-used-days 3 --if-below 40 --count 80`. Check that it
   keeps up as his level climbs (2-word sentences are allowed).

## Where things are

- **Code:**
  - `backend/app/services/listening_ladder.py` (features, difficulty, selection, styles,
    `speech_text`);
  - `backend/app/services/arabic_voice.py`;
  - `backend/app/routers/listening_ladder.py`;
  - `backend/app/routers/tts.py` (Hear first's free path applies `for_voice` to text of 3+ words);
  - `backend/app/services/tts.py` (`FREE_VOICE`, `FREE_RATE`);
  - `frontend/app/ladder.tsx`, `frontend/lib/listening-ladder.ts`;
  - generator `backend/scripts/generate_listening_sentences.py`.
- **Research:** in `research/listening-ladder-2026-12/`: `README.md` (design),
  `voice-text/README.md` (+ harness, `variants.py`, `tx.py`, item sets, `results/`) and
  `readout-2026-12-05.md`. Also `research/voice-comparison-2026-12-04/`,
  `research/edge-voice-quality-2026-12-04/` and `research/listening-phonology-2026-12/`.
- **Harness gotchas:**
  - It runs with `/Users/stian/src/alif/backend/.venv/bin/python`.
  - When `ALIF_BACKEND` points at a worktree, export `GEMINI_KEY` from the repo-root `.env`
    (`/Users/stian/src/alif/.env`; there is no `backend/.env`). Otherwise every judge call fails;
    the harness now exits with "judge failed".
  - The `current` variant calls whatever code is on the path. `old` reproduces the text before
    PR #404.
- **Notes:** `.claude/memory/project_listening_ladder.md` and `project_hear_first.md`.
- **Experiment log:** entries 2026-12-04 (6)–(11) and 2026-12-05.
- **No running processes, open branches or worktrees** from this session.

## Links into the transcript

- 12-04 10:34 Hear first request; 11:42–11:48 connected speech and voice search; 12:22 voice B
  chosen.
- 12-04 12:32–12:37 Easy Listening request; 13:21–13:55 UI and outcome rules.
- 12-04 14:17 endings, styles, repeats and the phonology page; 14:37 page review.
- 12-04 14:57 voice-text work; 15:50 the validation question; 12-05 11:45 this handoff.
