# Alif — Arabic Reading & Listening Trainer

## Project Overview
A personal Arabic (MSA/fusha) learning app focused exclusively on reading and listening comprehension. No production/writing exercises. Tracks word knowledge at root, lemma, and conjugation levels using FSRS spaced repetition. Combines LLM sentence generation with deterministic rule-based validation (clitic stripping + known-form matching).

**North-star metric:** genuinely-known words growing week over week (not activity/review volume). **The user's end goal is classical-literature breadth** — Quran, commentaries, medieval poetry, the full literary tradition — not just MSA. **Near-term curriculum preference (2026-07-09): contemporary literature first, to reach independent real-text reading sooner, while retaining a smaller path toward classical Arabic.** Curriculum and content choices should serve both horizons, not generic frequency lists alone.

## Quick Start
```bash
# Backend
cd backend
cp .env.example .env  # add API keys
pip install -e ".[dev]"
python3 scripts/import_duolingo.py  # import 196 words
python3 -m uvicorn app.main:app --port 8000

# Frontend
cd frontend
npm install
npx expo start --web  # opens on localhost:8081
```

## Architecture
- **Backend**: Python 3.11+ / FastAPI / SQLite (single user, no auth, WAL mode, 30s busy_timeout) — `backend/`
- **Frontend**: Expo (React Native) with web + iOS mode — `frontend/`
- **SRS**: py-fsrs v6 (FSRS-6 with same-day review support) — `backend/app/services/fsrs_service.py`
- **TTS**: ElevenLabs REST, `eleven_multilingual_v2`, PVC voice (paid; new speech needs `ALIF_AUDIO_ENABLED=1`). Confusion-pair word audio and, while ElevenLabs is off, `/api/tts/speak` (Hear first, Listening Mode) use the free Microsoft Edge voice `ar-SA-ZariyahNeural` (learner's choice) via `edge-tts` at `FREE_RATE` -30%. Since 2026-12-05 Easy Listening and Hear first sentences use Arabic Knight on `eleven_v4` while `ALIF_LISTENING_VOICE=eleven_v4` (prod), falling back to the free voice when ElevenLabs refuses (`tts.listening_generate_and_cache`); the learner is trying it and may pay for more credits. Audio cached by SHA256 in `backend/data/audio/`. Story audio in `backend/data/story-audio/`.
- **NLP**: Rule-based clitic stripping + known-form matching + CAMeL disambiguation + LLM disambiguation. See `docs/nlp-pipeline.md`.
- **Migrations**: Alembic for SQLite. Every schema change needs a migration. Auto-runs on startup.
- **Hosting**: Hetzner (46.225.75.29), venv + systemd (no Docker). Backend: systemd service `alif-backend`, port 3000, venv at `/opt/alif/backend/.venv/`. Frontend: systemd service `alif-expo`, port 8081 (serves the **web** version; since 2026-07-15 the iOS app is a standalone EAS `preview` build with expo-updates OTA — it embeds its JS bundle and does not touch Metro; see Deployment). Spanish Pilot: systemd service `alif-spanish-pilot`, port 3100. Polyglot: systemd service `polyglot-backend`, port 3002, fronted by an in-app reverse proxy at `/polyglot/*` (`backend/app/routers/polyglot_proxy.py`, mounted in `backend/app/main.py`, forwarding to `127.0.0.1:3002`) so the client only needs alif's port 3000. DuckDNS: `alifstian.duckdns.org`. Data at `/opt/alif/backend/data/`. Limbic at `/opt/limbic` (PYTHONPATH), cost DB at `/opt/limbic-data/llm_costs.db`.
- **Spanish Pilot**: Standalone UX-validation prototype at `spanish-pilot/` — separate SQLite, separate systemd `alif-spanish-pilot` on port 3100 (`/opt/alif-pilot/`). Norwegian UI, no English. Tests Alif's word-level SRS + intro cards + memory hooks on 60 Norwegian school students learning Spanish. See `spanish-pilot/README.md`. Does NOT share any code with main Alif backend — completely isolated.
- **Polyglot**: Sister app at `polyglot/` for Modern Greek (primary), Ancient Greek, and Latin. Separate Python package (`polyglot-backend`), separate venv (`polyglot/.venv`), separate SQLite (`polyglot/polyglot.db`), separate FastAPI process on port 3002 (prod; 3001 dev). Reading-as-mapping primary UX (lazy PDF intake → tap unknowns → next-page presumes rest known). Uses simplemma for lemmatization with a dual-provider LLM-in-context quality gate — Codex `gpt-5.5` primary + Claude failover via `polyglot/app/services/llm_cli.py`. FSRS + acquisition Leitner + leech engine ported from Alif (`/api/reviews/{submit,introduce,due,stats}`); `mark_lemma(state='unknown')` enrols into Box 1 immediately. **Do NOT confuse `backend/` and `polyglot/`** — see `polyglot/CLAUDE.md` for project-specific rules. **Mirror Alif's design and code by default; divergence requires a specific Greek/Latin-driven reason recorded in the change. Alif is the product of 100+ days of real-user iteration — do not redesign it.** See `polyglot/CLAUDE.md` § "Ground design and code in Alif". Frontend (`frontend/`) talks to both; user picks via a Globe tab driven by `frontend/lib/language-context.tsx`. Plan: after ~6 weeks of dogfooding both languages, extract a shared `alif_core/` Python package (FSRS, acquisition, session builder) — premature now.
- **LLM Cost Tracking**: All litellm calls auto-logged via `limbic.cerebellum.cost_log` callback. Sync to local: `python -m limbic.cerebellum.cost_log sync`. Reports: `python -m limbic.cerebellum.cost_log report --days 7`.
- **Sentence-review startup (deployed 2026-10-12)**: active queue pointer → fresh downloaded queue → stale downloaded queue → server only when empty. Next Session consumes preloads. Near-end warms material and downloads one queue; resume/reconnect refresh future queues with per-mode single-flight and a five-minute success throttle. No in-session queue swap; grammar loads from disk without network blocking. New intake still requires a non-prefetch build and may be deferred while maintenance downloads remain. An offline reserve of at least 30 cards (replaced every 3 h) is served only when offline or the server fails (2026-12-01); it is filled only when the app goes to the background, never during practice (2026-12-02). The review screen's offline store is memory first and written behind in small records; an answer or word tap never waits for storage (`docs/frontend-files.md`). See `docs/frontend-files.md` and `docs/scheduling-system.md`.
- **Offline**: AsyncStorage sync queue for all mutable actions. Auto-prefetch, background refresh, 12s fetch timeout with stale-cache fallback. See `docs/frontend-files.md`.

## LLM Architecture
- **Claude CLI (`claude -p`)** is the primary LLM backend for ALL batch/background text tasks — free via Max plan. Integrated into `llm.py` as `claude_sonnet`/`claude_haiku` model overrides (default when no override specified). Also: `generate_structured()` + `generate_with_tools()` in `claude_code.py`. **For JSON responses, prefer `json_schema=` over `json_mode=True`** — uses `--json-schema` constrained decoding which guarantees valid JSON. Without it, CLI models wrap JSON in explanation text that can fail to parse (caused a major verification bug 2026-04-14).
- **Model routing**: `claude_sonnet` for sentence generation (dense due-word sentences: GPT-6.1 Sol first, see below) and, since 2026-11-19, for the sentence quality judge (`review_sentences_quality`: Sonnet via Claude CLI first, then the `claude_haiku` chain; it rejects language errors only and reports odd scenes as `contrived` without rejecting), `claude_haiku` for enrichment + tagging + flags + disambiguation + verification. Story gen: Claude Opus via `claude_code.py` (retry loop).
- **Hybrid Codex provider (default since 2026-05-26)**: the `claude_haiku` alias routes through Codex CLI first (model `gpt-6.1-sol` since PR #283; `ALIF_CODEX_MODEL` overrides), then falls back to Claude CLI, then to the API chain. `claude_sonnet` (sentence + story generation) is never routed through Codex — the 2026-05-26 A/B (`research/codex-vs-claude-sentence-gen-2026-05-26.md`) showed Codex weaker on Arabic naturalness under vocab constraint. **One exception (2026-11-19):** dense due-word sentences (`generate_sentences_due_menu`) use the `gpt_then_sonnet` alias — Codex first, then exactly the `claude_sonnet` path — because the 2026-11-18 model check found GPT-6.1 Sol stored 55 of 96 dense sentences against Sonnet's 39 (`research/analysis-2026-11-18-model-check.md`). `ALIF_DUE_MENU_WRITER=claude_sonnet` restores Sonnet for that call; `ALIF_AUDIT_PROVIDER=claude` also switches it off. Ordinary per-word generation stays on Sonnet. A revoked Codex login (401) now starts the same 6-hour cool-down as a quota error. The flip on the audit/enrichment side is justified by `research/codex-vs-claude-enrichment-arabic-2026-05-26.md` (Codex canonical Arabic pattern names 9/9 vs Haiku 5/9; cultural notes 10/10 vs 3/10; 1.7× faster). Implementation: `backend/app/services/codex_cli.py` (Codex subprocess shim) + `_audit_provider()` / `_generate_via_codex_cli_with_logging()` in `llm.py`. Failover order for haiku calls: Codex CLI → Claude CLI → API chain. **Set `ALIF_AUDIT_PROVIDER=claude` to opt out** if Codex breaks. `ALIF_CLAUDE_HAIKU_CLI_MODEL` (default `haiku`) chooses the Claude CLI model behind the `claude_haiku` alias; prod sets it to `sonnet` while Codex is off (2026-11-15: haiku CLI took 52–68 s per structured call, sonnet ~5 s). API fallbacks are told the JSON schema, and a bare list returned for a single-array object schema is wrapped (`_fit_schema`). Plan: `research/alif-codex-migration-plan-2026-05-26.md`. Codex requires `codex` installed and authenticated (`codex auth`); on the prod server tokens live in `/opt/alif/.codex` (shared with polyglot). A `json_mode=True` call with no `json_schema` goes to Codex as a plain call whose reply is parsed (2026-11-21: the placeholder schema was rejected with a 400 on every call, hidden behind the fallback); Codex failure messages start with its own `ERROR:` lines. All `codex exec` calls pass `-c tools.web_search=false` — web search is on by default for gpt-5.6 models and made it cite dictionary URLs (`utm_source=openai`) inside stored learner-facing text (memory hooks, 2026-07-25).
- **Sentence generation defaults to the bounded legacy batch path** — `batch_generate_material` (and by delegation `generate_material_for_word`) uses one Sonnet generation call plus deterministic validation, batched mapping verification, and Haiku quality review. The tool-enabled self-correct session in `app/services/sentence_self_correct.py` is available only when `ALIF_USE_LEGACY_BATCH=0`; keep it off for production cron/background work until the empty structured-result failures seen on 2026-05-12 are fixed.
- **Latency-sensitive paths use Anthropic API directly** (`model_override="anthropic"` in `llm.py`) — CLI subprocess startup adds ~2-3s which is unacceptable for interactive UX. Current direct-API paths: interactive chat (`/api/chat/ask`). **Do NOT change these to CLI without asking** — the speed difference matters.
- **API fallback chain** (when CLI unavailable): `gpt-6.1-sol` -> `claude-haiku-5-5` (`opus` override: `claude-opus-5-5`). These names are pinned in `llm.py` `MODELS` and do not follow releases the way the CLI aliases (`sonnet`, `opus`) do; the API chain sends no `temperature` because the current generation rejects it. Model check 2026-11-18: `research/analysis-2026-11-18-model-check.md`.
- **Gemini**: OCR/Vision ONLY (`ocr_service.py`). Keys: GEMINI_KEY (OCR only), OPENAI_KEY, ANTHROPIC_API_KEY in `.env`.
- **Claude CLI on server**: `/usr/bin/claude`, authenticated via `claude setup-token`, Max plan.

## Reference Docs

Vocabulary/attention investigation (2026-09-19):
`research/analysis-2026-09-19-vocabulary-attention.md` and its reproducible evidence
folder cover the current reading goal, source-tier dominance, rank/mapping limits,
slow-lane omissions, and proposed attention dispositions. This is analysis, not an
activated policy; verify live deployment separately from merge/implementation labels.

Book-frequency steering (`book_frequency_v1`, 2026-11-25): `book_frequency_entries` (built by
`scripts/build_book_frequency.py` from BAREC book text, corpus file on the server only) ranks
words by running-text count, including words Alif lacks. While it has rows and
`ALIF_BOOK_FREQUENCY_LANES` is not `0`, it replaces the fused core rank in the due lanes
(main lane = book rank <= 2,000, acquiring, or the learner's own reading), in
`automatic_attention_v2`'s broad-frequency test, in intake tiers and in leech reintroduction
order. Do not use `frequency_core_entries` to judge what is frequent or missing: it ranks
in-vocabulary lemmas first. Do not judge whether the learner knows a word by matching list
headwords against `lemma_ar_bare`; measure on running text with the resolver. See
`research/analysis-2026-11-25-vocabulary-coverage.md`; progress at `/api/stats/book-frequency`.

Optional intake sprint (2026-12-27, `app/services/intake_sprint.py`): a private
`ALIF_INTAKE_SPRINT` file can temporarily raise the allowances below and mix selected topic
and reading lemmas into top-book intake. Requires the novel sprint and frequent intake.
See `docs/scheduling-system.md` for the gates and rollback. Never commit learner lists.
A private `tracker` object enables the Today, session summary and Stats tracker (`frontend/lib/review/SprintTracker.tsx`).
`GET /api/review/sprint` returns aggregate progress only, including during intake pauses.

Frequent-word intake (`frequent_word_intake_v1`, 2026-11-25, `app/services/frequent_intake.py`):
words with book rank <= 2,000 and open textbook targets (`alkitaab_part1`, `madinah_book1`)
have their own intake allowance (12 new and 6 reintroduced leeches a day, closed at 40
frequent words in Box 1), checked inside `start_acquisition()` after the ordinary budget
refuses. It exists because learner picks keep Box 1 loaded and held ordinary intake and
leech reintroduction at zero. Do not fold it back into the Box-1 recovery trigger; rollback
is `ALIF_FREQUENT_WORD_INTAKE=0`. Constants in `docs/scheduling-system.md`.

Engagement and tuning check (2026-11-18): `research/analysis-2026-11-18-engagement-and-tuning.md`
(activity history, FSRS calibration, new-word throughput per card, the stalled automatic intake).

| Doc | Contents |
|-----|----------|
| `docs/scheduling-system.md` | Word lifecycle, session building, FSRS/acquisition phases, all constants |
| `research/analysis-2026-11-20-missed-word-recovery.md` | Review data after the Nov 2026 dense cards; basis for the missed-word lane, acquiring reserve and fragment trials (the phrase follow-up trial ended early on 2026-11-25; see the experiment log) |
| `research/novel-sprint-2026-10/README.md` | **Paused by the learner 2026-11-18** (targets retired; `ALIF_NOVEL_SPRINT=1` stays on for its intake budget). Was: finish *Men in the Sun*; weekly L1 oral-recall + speed test; `reading_targets` intake policy; weekly log |
| `docs/backend-services.md` | All backend service descriptions with key behaviors |
| `docs/frontend-files.md` | All frontend screens, components, and infrastructure files |
| `docs/data-model.md` | SQLAlchemy models and table schemas |
| `docs/api-reference.md` | Full API endpoint reference |
| `docs/discover-api-integration.md` | External-service integration guide for `/api/discover/*` (Dragoman-style vocab discovery from Arabic text) |
| `docs/nlp-pipeline.md` | NLP pipeline: clitic stripping, CAMeL Tools, morphology |
| `docs/review-modes.md` | Full UX flows for all review modes |
| `docs/scripts-catalog.md` | All import, backfill, cleanup, analysis scripts |
| `docs/design-principles.md` | Feature-level design decisions (lemma identity, intro cards, tashkeel, fonts, graduation, etc.) |
| `~/src/bookifier/bilingual/RUNBOOK.md` | Bilingual EPUB build pipeline (AR + tashkīl + faithful EN). Use when generating reader-grade bilingual material from raw Arabic text rather than studying it inside alif. |

## Parallel Reading experiment

Deployed 10 October 2026 to private HTTPS web and the installed iPhone preview OTA.
The shared `/parallel` tab bundles Arabic/Ancient-Greek/Latin/Russian/English editions for
passage-first reading, saves device-local bookmarks and settings, and restores the
last visible tab on a normal cold start. Its experiment journal and interaction
logs are scheduling-inert; no normal book-completion/review endpoints are called.
Edition two is deployed (10 October 2026) and adds exact-token contextual word help, English support and compact
controls with a fixed passage-navigation bar; edition-one bookmarks/outbox events
migrate without losing history. The transient Arabic root screen is launch-gated so restoration cannot build a
review session. See `docs/parallel-reading.md` for content, persistence and limits.

Sentence review continues automatically across ten-card batches (2026-10-15). Missing-word Quick checks use elapsed time, persist across app restarts, and never run automatically at a batch ending. See `docs/scheduling-system.md` §19.4 for protocol v3.

## Review Modes
Sentence review keeps the progress header focused on review controls; it has no passage-reading link or reading prompt.
Supported chapter reading (`/read`) preserves its no-review-credit behavior, with temporary vocabulary reminders and optional voice/text feedback. Under automatic attention v2, repeated uniquely resolved word help in distinct paragraphs can inform later maintenance eligibility. See `docs/supported-reading-chapters.md`; do not route its help/completion through review-credit APIs.

Reading review layout: revealed cards hide the tabs and pin actions above the safe area; Arabic/English and the minimizable word explanation share a scroll area, with the failure reasons in one full-width row under the explanation. See `docs/review-modes.md` for details.

Dialect Lines (`app/dialect.tsx`, under More since 2026-12-04, `/api/dialect`) plays single lines from recorded TV episodes (Layl) and the Egyptian clips, with blind → Arabic → English reveal and series of other lines sharing an expression. It has its own `dialect_line_state` table and no lemma, FSRS or acquisition effects; its lines and audio stay out of Git in `data/dialect/`. Egyptian Clips (`app/clips.tsx`, `/api/clips`) is an isolated dialect listening practice with its own progress table and no lemma, FSRS or acquisition effects. Its transcripts and videos are third-party content kept out of Git in `data/clips/`.

Easy Listening (`app/ladder.tsx`, the Listen tab, `/api/listening-ladder`, 2026-12-04) is pure listening on its own sentences (`listening_items`, written by `scripts/generate_listening_sentences.py` from words with stability ≥30 days and checked token by token). A difficulty model (`app/services/listening_ladder.py`: length, syllables, word strength, form changes, clitics, connected-speech junctions, repetition, speech rate) and an Elo-style learner level pick cards near 80% understood by ear: length grows first, then speed (−30% → 0%). Every review stores its feature vector and prediction so the weights can be refitted. It reads FSRS stability and never writes lemmas, ULK, FSRS or acquisition: a word missed by ear is a listening gap, not forgetting. The audio text is respelled by `app/services/arabic_voice.py` (pausal last word, ة → هْ, shadda + sukun, bare pausal al- word, tanwīn after alif; the no-endings style keeps endings on al- words and before al-) because the Edge voice otherwise says something other than the text; measure any change with `research/listening-ladder-2026-12/voice-text/harness.py`. "Odd sound" (2026-12-05) lets the learner flag a clip; `scripts/check_odd_sounds.py` has two Gemini judges sort each departure into variant or error (a diagnostic script, like the harness; Gemini is not in any app path). See `research/listening-ladder-2026-12/README.md`.

Grammar checks (`/api/grammar-checks`, 2026-12-18; `app/services/grammar_checks.py`) show one Arabic word or sentence with four translations that differ in a grammar point (number, comparative, person, role, tense). Items are authored, checked against firm words by `scripts/import_grammar_checks.py` and kept in `grammar_check_items`; answers go to `grammar_check_answers` and never to lemmas, ULK, FSRS, acquisition or `review_log`. The app screen is `app/grammar.tsx` (More → Grammar Checks, 2026-12-20; logic in `lib/grammar-checks.ts`, answers and undos through a stored outbox); the backend also serves the same practice as a page at `/api/grammar-checks/page`. Since 2026-12-20 reading review also shows one grammar check after every fifth sentence card (`grammar_interlude_v1`: `lib/review/use-grammar-interlude.ts`, `GRAMMAR_EVERY`; items from `next?due=true`, where a right answer rests an item 20 hours and two in a row 30 days; outside the session queue, no scheduling effect; 0 switches it off). After a wrong answer each wrong option shows the Arabic that would say it (`contrasts_json`). See `research/grammar-checks-2026-12/README.md`.

Walk episodes (pilot, 2026-11-21): `scripts/generate_walk_episode.py` writes a two-host Arabic conversation from firm words only (stability ≥ 30 days), verifies every token with the running-text mapper, and voices it for the Podcast screen (`format_type="walk"`). It reads the database only; hearing an episode gives `times_heard`, never FSRS or acquisition credit. New speech still needs `ALIF_AUDIO_ENABLED=1` for that run. See `research/walk-audio-2026-11/README.md`. Since 2026-11-21 a daily cron (`deploy/alif-walk-daily.sh`, 04:00) makes one episode a day from the topic queue (`app/services/walk_episodes.py`) and stops after four episodes in a row with neither completion nor feedback; the rating buttons move the firm-word threshold (14/30/60/120/240 days); `/api/podcasts/feed.xml` is the private podcast feed. This is the only path that spends on speech unattended: do not remove the stop rule. Bridge episodes (`scripts/generate_bridge_episode.py`, `format_type="bridge"`, pilot 2026-11-21) wrap an authentic recording: fragment, glossed hard words, simple-Arabic retelling, fragment again; made by hand per recording, source audio stays out of Git.

See `docs/review-modes.md` for full UX flows. Modes: Sentence-First Review (primary), Reading Mode, Listening Mode, Learn Mode, Story Mode, Quran Reading Mode (suspended 2026-04-07), Podcast Mode. The bilingual Book Reader is deliberately passage-first rather than a review card: opening and drafting are inert; only a successful Next commits exact-range evidence. Clean policy uses Box-2 recognition floors and authoritative rating-1 misses. Guided policy leaves unintroduced words inert behind inline glosses; repeated reading relevance may later select them through ordinary capped Box 1. Under automatic attention v2, clean reading also stages new vocabulary; legacy enrollment buttons cannot override automatic eligibility. Already introduced, maintained taps remain rating-1 misses. Reading support/parked words never schedule from a lookup alone.

## Hard Invariants
These rules have all caused production bugs or data corruption when violated. For feature-level design details (intro cards, tashkeel, fonts, graduation tiers, etc.), see `docs/design-principles.md`.

- **FOUNDATIONAL: Every word in every sentence produces learning evidence** — every non-function word remains visible to the review engine: acquisition and fragile/due FSRS words get normal scheduling credit, while all appearances retain encounter and exact-token evidence. Under `automatic_attention_v2`, non-maintained words preserve token/encounter evidence without scheduling. `automatic_attention.py` selects eligibility using broad non-Quran frequency, authentic reading recurrence and maintenance cost; new external/book vocabulary stages for automatic evaluation (intake remains capped at 0–2/day). **Learner picks** (`learner_pick=True` from the Snap-Add, textbook-scan and pre-read actions only; sources in `LEARNER_PICK_SOURCES`) skip staging and the daily/recovery budget and rank above reading targets, but never resume `parked` rows or restart a word with review history (2026-11-15; `docs/scheduling-system.md` "Learner picks v1"). There are no learner classification controls or required opt-ins. All operational gates use `attention_policy.py`; identity-QA parked words must never auto-resume. The separate `low_energy_maintenance_v1` exception is: a clean reading-mode **collateral** appearance of a `known`, not-due FSRS word at retrievability ≥0.97 is exposure-only and must not advance its due date. Primary words, due words, red/yellow outcomes, acquiring/learning/lapsed words, listening, and low/unknown retrievability still schedule normally. Encountered words that appear in reviewed sentences are auto-introduced through `start_acquisition()` unless the true-new cap defers them; cap-deferred words keep `encountered`, increment `total_encounters`, and may promote later. During the experiment the cap is 2/day (legacy rollback: 30); `leech_reintro` bypasses it. Do not widen the exposure predicate without a new versioned experiment.
- **Acquisition provenance is not episode type** — `UserLemmaKnowledge.source` records the durable curriculum/source (`book`, `textbook_scan`, `frequency_core`, etc.). `acquisition_episode_kind` records why the current acquisition episode began (`new` or `leech_reintro`). Never overwrite meaningful provenance to mark a leech restart, and never count an explicit `leech_reintro` episode as net-new intake. Historical NULL-kind rows are not safe to rewrite without a reviewed production dry-run.
- **Recovery permission uses strict debt + primary evidence** — under `low_energy_maintenance_v1`, the true-new recovery budget is `0/1/2` (legacy rollback: `0/8/30`; under `novel_sprint_v1`, env `ALIF_NOVEL_SPRINT=1` layered on maintenance since 2026-10-04: cap 8, ladder 20/60 cards, budgets `0/4/8`) and activates at actionable/protected Box 1 ≥5, due Box 2 ≥30, or strict main-lane FSRS due ≥750. Under maintenance, a due Box-1 word left unserved through seven learner-active UTC days leaves the Box-1 count (it stays selectable; inactive days never qualify). The FSRS count excludes function/inert rows and variants shadowed by known/learning canonicals. Permission is earned only from primary reading cards/accuracy, never collateral rows or passage child logs. Do not replace this with a raw due count or blended ReviewLog accuracy.
- **A word-card hit never closes a miss; reserved cards protect misses and acquiring words** — under `missed_word_recovery_v1` (2026-11-20) an established word's sentence miss (rating 1 or 2) stays open until two correct *sentence* reviews since (three after a missed word card). Open, due misses bypass focus cohort and get up to 30% of base cards — scoped to book main-lane words (`book_rank <= 2,000` or active reading picks via `filter_recovery_lane_misses`, rollback `ALIF_MISSED_RECOVERY_MAIN_LANE_ONLY=0`) when `book_frequency_v1` is active (2026-12-06); due acquiring words get up to 40% (`acquiring_reserved_v1`; 30% until 2026-11-25), interleaved 3:1 frequent vs. other (`FREQUENT_ACQUIRING_RATIO = 3`, was 1:1 until 2026-12-06). Do not key miss priority on the `lapsed` state label (a correct word card clears it) and do not remove the reserve while card score is coverage ** 1.5: dense due-word cards then take every base slot (acquisition reviews fell to 1 of 195 on 19–20 Nov 2026). The leech rule yields to this lane: an established word with an open miss is not suspended until the run has three sentence or phrase misses (`leech_service.recovery_lane_has_priority`, learner decision 2026-11-21); do not let a leech verdict take a fresh miss out of the lane. Fragments in `word_fragments` are not sentences: no `sentence_words`, no word-level credit, never selected as sentence cards. Under `fragment_followup_v1` (2026-11-20; the randomized trial ended 2026-11-25, `FOLLOWUP_AB_ACTIVE = False`, so this applies to every miss with a phrase in stock, except a miss with a named mix-up since 2026-11-27, which gets no word cards at all) a missed word gets a phrase card as its scheduled follow-up (`review_mode="fragment"`, word-only review of the target), but the last success needed to close a miss must be a full sentence. The retry-card trial (`fragment_retest_v1`) is off (`RETEST_AB_ACTIVE = False`). Running since 2026-11-25: `verb_phrase_forms_v1` hashes each verb into `varied` (its phrases must include present-tense forms) or `standard`; read out at the sentence that closes the miss. The phone submits reviews through `/api/review/sync`: any post-review step added to `/api/review/submit-sentence` must be added there too (the first fragment trigger was not, and never fired).
- **Snap reasons open misses, never reviews** — a reason on a Snap tap for a word in FSRS review writes `lookup_misses` (`opens_miss`), which `open_misses()` reads as a rating-1 miss (`lookup_miss_v1`, 2026-11-26). It must not write `ReviewLog`, FSRS state or seen/correct counters, and must not raise `misses_in_run` (a reading tap never moves a word toward suspension).
- **A stored gloss is the word's general meaning, never one sentence's** — discover/Snap/pre-read glossing returns `gloss_en` (general, stored on Add) and `gloss_here` (the sentence meaning, display only); an idiom goes to `word_add_contexts.phrase_json` and the word card. Lemma 4990 أَبْصَرَ was stored as "was born" before this split (2026-11-26).
- **A gloss is widened only through the gloss gate** — every "broader" proposal (pre-read, Snap tap/chips/page pass, add contexts, story import, textbook scan) is judged by `services/gloss_gate.py` (rules, then an independent Claude Opus judge that sees same-root entries and Wiktionary senses) inside `check_senses` / `check_lookup_sense`; `preread_service.regloss` writes only `regloss["approved"] is True` and keeps memory hooks. Do not add a gloss write that bypasses it. Unchecked widenings wrote 14 bad glosses of 113 on 2026-11-26 (حَيّ → "life"); the gate refused all 14 and approved 62 of 78 good ones (`research/snap-prematch-2026-11/README.md`).
- **A reintroduced leech gets a fresh treatment episode** — lifetime `times_seen`/`times_correct` stay preserved, but suspension evidence for `acquisition_episode_kind='leech_reintro'` begins at `acquisition_started_at` and needs five fresh reviews before a verdict. Reintroduction admission is independently capped at 8/UTC day and closes at due Box 2 ≥30, strict main-lane FSRS due ≥750, or Box-1 load: under `low_energy_maintenance_v1` (v1.1, 2026-09-17) occupancy ≥4 counting not-yet-due rows, so a reintroduction can never by itself trip true-new recovery; legacy rollback uses actionable Box 1 ≥20. Never let pre-treatment failures immediately re-suspend a word after a Good/Tier-E review.
- **Speculative prefetch must not change learning state** — calls with `prefetch=true` pass `allow_intro_mutations=False`: no ULK creation/promotion, acquisition start, or intro-budget consumption. A speculative response must also exclude a card that needs a cold-word promotion to preserve intro-first ordering. Stateful introduction happens in a fresh non-prefetch build or in `intake_pass.run_intake_pass()`, which `/api/review/sync` queues once per reviewed session (2026-11-18: the phone builds almost only prefetched sessions, so introduction had stopped); a practised name (`word_category="practiced_name"`) graduates on one correct acquisition review.
- **No bare word cards in review** — ONLY sentences. Generate on-demand or skip if no comprehensible sentence.
- **Passage efficiency is measured at word level** — session and lifetime activity must separate review cards, passage cards, child sentences, Arabic running words, and reviewed-lemma judgments. Red/yellow word rates are the primary passage-versus-sentence outcome; do not promote whole-card “fully understood,” which is mechanically length-confounded. V2 generated passages are 35–45 mapped running words, repeated selected targets must vary mapped surface form, and revealed passages pair each Arabic child sentence with its translation.
- **No LLM calls in session build critical path** — `build_session()` must stay fast (<1s). All LLM work happens at generation time or in `warm_sentence_cache` background tasks. A previous synchronous verification gate caused 30-60s timeouts (2026-03-17).
- **No on-demand sentence generation in session build** — sessions build entirely from pre-generated sentences (DB queries only, <1s). **`warm_sentence_cache()` (live, post-session background task) is the primary generator** — it produces the bulk of sentences for the focus cohort + acquiring-rescue + intro candidates. Passage generation (warm-cache phase 3e and `maintain_short_story_supply.py`) is off while `MAINTENANCE_PASSAGE_REVIEW_ENABLED` is `False` (2026-11-21). The 3-hourly cron (`deploy/alif-update-material.sh`) runs maintenance only (Step A generation is off, `--max-step-a-sentences 0`) plus `refill_due_deficit.py`, which covers the one gap warm-cache misses: FSRS-due words outside the focus cohort with zero reviewable sentences. The `material_jobs` coordinator queue was retired 2026-06-16 (never drained; see experiment-log). All paths still go through the single verified pipeline (`batch_generate_material` / `generate_material_for_word`). Since 2026-11-18 the warm cache also runs `generate_due_menu_material()` (phase 3f): a stock of sentences that each carry 4–6 FSRS-due words, built from a menu of due words through the same multi-target verified path. The per-card ceiling `MAX_DUE_WORDS_PER_SENTENCE_CARD` is 6 (was 4).
- **All sentence generation must go through `generate_material_for_word()`** — this is the single verified pipeline: disambiguation -> LLM verification -> correction -> `mappings_verified_at`. Never create a separate generation path that skips verification — this was the source of 29 bad-mapping flags (2026-03-21 fix).
- **A lemma's `pos` is shown to the mapping verifier** — a wrong label (a verb stored as a noun) makes the verifier flag a correct mapping, and the sentence is rejected. This was the largest cause of rejected dense sentences on 2026-11-18 (448 labels corrected 2026-11-19 with `scripts/audit_lemma_pos.py`). Set `pos` correctly when creating lemmas, in the short spellings (`verb`, `noun`, `adj`, `adv`). Since 2026-11-19 `run_quality_gates()` gate 2b (`lemma_pos_check.check_new_lemmas`) corrects the label on every import and logs `import_form_gloss_conflict` when the Arabic form and the gloss describe different words. Lookup code that branches on `pos` must accept both `adj` and `adjective`.
- **All root creation goes through `find_or_create_root()`** (`morphology.py`) — roots are keyed by exact string, so creating one directly stored the same root once per hamza seat (أ.م.ن / ا.م.ن / ء.م.ن) and split its word family; 31 families had to be merged on 2026-11-25 (`scripts/merge_split_roots.py`). The helper reuses any hamza spelling and leaves a root with a non-initial plain alif unset (it may be و, ي or a hamza).
- **All import paths must call `run_quality_gates()`** — centralized post-creation pipeline in `lemma_quality.py`. Runs: finalize -> variant detection -> enrichment -> stamps `gates_completed_at`. **Model-level guard**: `select_next_words()` and `_build_reintro_cards()` filter out lemmas where `gates_completed_at IS NULL` — ungated lemmas never appear in sessions.
- **Running-text mapping must retain the full surface and use the surface-aware resolver** — build with `build_comprehensive_lemma_lookup()`, then use `map_tokens_to_lemmas()` for sentences or `lookup_lemma_id(surface, lookup)` for one token. `lookup_lemma()` is a bare-form internal primitive: do not pass it a raw running token after stripping away identity. The surface-aware path applies exact identity before clitic stripping, CAMeL disambiguation, and normalized collision handling. Bare hamzated `أن`/`إن` and prefixed `بأن`/`وإن`/`وأن`/`فأن`/`فإن` are contextual two-identity sets, never fixed aliases; unhamzated `ان`/`فان` are unresolved, exact madda `آن` stays lexical, and `بان` remains lexical. Productive attached-pronoun forms under the approved و/ف/ب prefixes canonicalize to base `أَنَّ`/`إِنَّ` while preserving `SentenceWord.surface_form`; legacy compound lemma rows do not steal those surfaces. Stored lexical `لأنّ` and its pronoun forms beat derived prefix aliases, exact `لِأَنْ` remains `أَنْ`, and unsupported ب+إن compositions fail closed. The only approved exact-running-text aliases are fully vocalized `أُنَاسٌ` → `نَاسٌ` and `فَقَدْ` → `قَدْ`: register them only when the destination identity is unique and gated and no exact source identity exists; preserve the visible surface, replace the bare target identity, and fail closed through CAMeL, proper-name, import, story, OCR/Quran, analysis, and repair fallbacks if any precondition fails. Never generalize them to unvocalized or other case forms. Verifier mutations must go through `apply_corrections()`, which accepts only the already-resolved exact destination for a governed surface; `correct_mapping()` must not learn a broad alias shortcut. Strict citation lookup remains separate and may resolve these exact fully vocalized identities without enabling running-text fuzziness. Target spelling is only a candidate signal: map exact identity first, then recompute target flags after every verifier disambiguation/correction and reject publication if the required canonical target disappeared. Classify each token by the **resolved lemma's** attributes — `_is_function_word(lemma_ar_bare)` and `word_category in {proper_name, onomatopoeia}` — NEVER a surface-only check (it misses clitic-attached forms, e.g. بعضهم→بعض, inflating gaps) or a CAMeL POS guess for proper names (`word_category` is authoritative). Reference impl: `scripts/reading_readiness.py` `analyze()`. When several lemmas share a bare key (خَرَجَ/خَرَّجَ, نَقْل/نَقَلَ), the resolver chooses by the token's own hamza, tashkeel and clitics, so keep the tashkeel on the surface you pass; a match nothing decided carries `homograph_tie` with the siblings in `alternatives`, which is not `is_guess` and must not be routed to a new-word path (`docs/nlp-pipeline.md` § "Homograph keys"). Shortened forms of weak verbs (لَمْ يَنْسَ, لَمْ يَقُلْ) are considered after the layers answer, from a side index and only on the token's marks or a preceding لَمْ / لَا (2026-12-18): pass `preceding=` (the token before, same clause) to `lookup_lemma_id()` wherever the caller has the sentence, never add these forms as lookup keys, and treat the resulting tie like any `homograph_tie`; rollback `ALIF_SHORT_VERB_FORMS=0` (`docs/nlp-pipeline.md` § "Shortened forms of weak verbs"). Source-specific lexical inputs with independent annotations (for example `quran_frequency.resolve_qac_lemma`) may use the shared bare primitive because they are not running-token surfaces. Don't hand-roll tokenize+normalize+classify for analysis/import/scan work (2026-06-03 lesson). **A match is not equally trustworthy across layers (2026-11-18):** pass a `LemmaMatchProvenance` to `lookup_lemma_id()` / `lookup_lemma()` whenever the result is shown or stored without a contextual check, and treat `is_guess` (layer `camel`: no vocabulary key matched, CAMeL chose the lemma) as "no match" — on real book pages that layer was wrong on 57% of its matches (وزارة → زَارَ). The textbook scan and `_create_story_words` do this; `map_tokens_to_lemmas()` flags the token (`via_camel`) for the verifier instead. Such a caller also passes `strict_fallback=True` (the CAMeL last resort accepts only a lemma's own headword with matching hamza). Since 2026-12-20 both modes resolve an accusative-alif surface without the alif first (`ALIF_ACCUSATIVE_ALIF_FIRST=0` restores the old default mode) and let a whole-word match the marks contradict yield to a clitic parse the marks fit (`ALIF_CONTRADICTED_EXACT_YIELDS=0`); see `docs/nlp-pipeline.md` § "Accusative alif and contradicted whole-word matches". A marked noun or preposition + "my" (عَمِّي, جَدَّتِي) is read by `_my_reading()` (`ALIF_POSSESSIVE_MY=0`); do not add ـي to `ENCLITICS`, where it would apply to unmarked text. Current strict callers: `discover_words_in_text` (`/words`, `/snap`, `/lookup`, pre-read), `ocr_service._lookup_vocabulary_match`, `story_service._create_story_words`, `scripts/bookify_arabic.py`, `scripts/reading_readiness.py`. **Never pass it from `map_tokens_to_lemmas`, sentence generation, corpus/book import or mapping verification** — those rely on the wider match and check it with an LLM (124 verified pairs would become unmapped). Do not remove the CAMeL last resort (it carries ~8% of verified app-sentence mappings) and do not let CAMeL replace an agreeing clitic parse onto a lemma's own bare form with an unrelated lemma. Evidence: `research/analysis-2026-11-18-resolver-collisions.md`.
- **Exact-alias uniqueness is inventory-wide** — exactly one stored destination identity may exist and that sole row must be gated. A gated destination plus an ungated duplicate is ambiguous and must fail closed. Rebuild a lookup after any commit that can create identity rows; never carry its alias metadata across independently committed batch items.
- **Every sentence_word must have a lemma_id at *display* time** — two distinct gates:
  - **Storage gate**: book/corpus imports MAY persist `SentenceWord` rows with `lemma_id IS NULL` for surface forms not in the vocabulary at import time, so authentic passages aren't lost. This is the only path allowed to do so.
  - **Reviewability gate**: every selection query that returns a sentence to the user adds `reviewable_sentence_clauses()` from `app/services/sentence_eligibility.py`. A sentence with any NULL lemma_id, missing `mappings_verified_at`, stale verification before `MAPPING_VERIFICATION_MIN_AT` (currently 2026-05-17 18:59, in `sentence_eligibility.py`), or any corpus lifecycle sentinel is invisible regardless of `is_active`: `2000-01-01` is a transient claim, `2000-01-02` is a durable inventory/mapping blocker, and `2000-01-03` is a durable completed linguistic-QA rejection. Ordinary rescue/reverification may retry the first, never the durable two. For `source in {"book", "corpus"}`, a completed quality review is also fail-closed: both `quality_natural` and `quality_translation_correct` must be exactly true; legacy authentic rows with no completed review retain their historical eligibility.
  - **Stale links**: step 0c (`services/lemma_remap.py`, 2026-11-26) re-resolves every stored link in `sentence_words`, `story_words` and `quranic_verse_words` (all lemma sources) and moves a link only when the resolver is sure, the surface spells the new noun/adjective (headword or stored plural/dual/feminine) and not the stored lemma, and a Claude Opus judge confirms it in context; verdicts are cached in `lemma_remap_verdicts`. A word stored before its own lemma existed otherwise keeps the look-alike forever (نهر on نَهار "day time" since April). Since 2026-12-18 it also proposes shortened weak verbs after لَمْ / لَا that the resolver selects outright (لَمْ يَعُدْ stored on وَعَدَ), keyed on particle plus surface and judged the same way. Do not add a remap that skips the judge or covers only some sources.
  - **Healing**: `update_material.py` step 0b runs `fix_null_lemma_ids.remap_unmapped_sentence_words` every cron pass — re-tries comprehensive lookup, and auto-creates `word_category="proper_name"` lemmas for residual unmapped surface forms detected as proper names. New common-word imports activate stuck sentences automatically on the next pass. Mapping uses `build_comprehensive_lemma_lookup()`.
  - **Proper-name lemmas** are inert: filtered from `word_selector` (no auto-introduction), excluded from comprehensibility scaffold count in `sentence_selector`, and skipped in `sentence_review_service` (no FSRS / acquisition credit). They exist solely so the SentenceWord row carries a real `lemma_id`. **One exception: names a Pre-read batch picks are moved to `word_category="practiced_name"`** (`preread_service.practice_names`, learner decision 2026-11-15) and are scheduled like vocabulary; inert filters must keep keying on `== "proper_name"` so that category passes them, and `practice_names` refuses to relabel a lemma that resolves to an ordinary word. **Filter sites all key on `word_category='proper_name'`, not on `pos='noun_prop'`** — these are independent fields, and CAMeL-driven imports populated only `pos`. A `before_insert` listener in `models.py` (2026-05-06) now forces `word_category='proper_name'` whenever `pos='noun_prop'` and category is NULL, so the two fields can't drift apart at row creation. Past leak: 101 lemmas including Thameena, Al-Razi, Bakr, Zakariya appeared as full intro cards before the fix.
- **Authentic corpus enrichment is always scoped, inventory-closed, source-preserving, and two-phase** — use `update_material.py --only-corpus-enrichment` (or the explicitly opted-in full-workflow Step A2) with `--kind` and/or repeatable `--corpus-sentence-id`; kind and IDs intersect. A bounded deterministic preflight advances a scope-specific cursor, exposes prospective mapping/inventory risk before LLM calls, and skips guaranteed-incomplete rows. Preparation performs early Arabic/translation QA, requires an explicit verifier verdict for every row and ambiguity, retries only the exact unavailable/invalid row, requires gated lemmas for both lookup and correction, and uses content + mapping-state compare-and-set writes across every external call so stale verdicts cannot overwrite concurrent text or `SentenceWord` work. A concurrent edit preserves the external work, keeps the row inactive, and independently clears only an unchanged mapping or QA stamp; a translation write also guards the exact Arabic sent to the provider. When tashkīl is missing, provider Arabic is only a harakat proposal: exact NFC content tokens and word boundaries must match, only U+064B–U+0652 may transfer, and the final text is rebuilt from the source so spelling, punctuation, spaces, digits, and tatweel stay authoritative. Letter substitutions (`ى`/`ي`, hamza identity, etc.), word joins/splits, dagger alef, and conflicting/orphan marks retry the row. Enrichment writes Arabic/transliteration only when tashkīl was missing and translation only when translation was missing—provider echoes may never replace an existing field. For a controlled API retry only, `ALIF_CORPUS_ENRICH_PROVIDER={openai,anthropic}` pins that API; unset preserves the normal Codex CLI → Claude CLI → API chain. The one approved non-provider exception is the immutable exact-seven Chapter 1 manifest in `prefill_momo_ch1_curated_2026_07_30.py`: it may CAS-write only independently reviewed Arabic, English, and version-pinned reviewed transliteration after a hash-pinned plan on clean deployed `main` plus a fresh backup whose checksum, Alif schema, exact source preimages, and static live correspondence all verify; it must then re-enter this normal pipeline with activation zero. Never generalize that script into a caller-supplied override or use it for the three excluded rows. Corpus preparation never creates vocabulary—not even proper-name or frequency-core rescue lemmas. Inventory/mapping failures become the durable Jan-2 blocker; completed linguistic QA failures become Jan-3; a target that becomes temporarily suspended during external work is a transient retry and preserves any prior Jan-2 disposition. Only explicitly named Jan-2 rows may be retried with `--corpus-retry-blocked` after separately confirmed source/inventory curation. Successful rows remain inactive. Preparation and activation limits must never both be nonzero: prepare with `--corpus-activate-limit 0`; activate only with `--corpus-limit 0`. Once a `source in {"book", "corpus"}` row has completed QA, **only this governor may activate it**—due-dense salvage and green-page book reactivation exclude it. Activation defaults to zero, is capped at 20, and treats the read-only plan as advisory: one short SQLite writer boundary reloads live capacity plus selected-lemma demand, then planned parent/mapping snapshots and the ceiling are checked before visibility. It blocks acquiring/no-FSRS-demand rows, never retires material, and invalidates stale derived stamps rather than trusting a changed row on the next pass. Never enable corpus cron globally or bulk-reset durable sentinel debt.
- **Published *Momo* provenance is a QA context, never a QA bypass** — `sentence_quality_review_input()` may attach only the allowlisted, versioned `MOMO_PUBLISHED_ARABIC_V1` policy, and only from live row metadata `source="corpus"` plus `kind="momo_book"`. It tells the reviewer that `مُومُو` is the established foreign protagonist name and that translated literary prose may be mildly formal, while explicitly preserving strict grammar, tashkīl, coherence, and English-accuracy checks. The public reviewer splits unlike policy keys into separate calls and rejoins by input index; unknown keys fail before a provider call. Corpus pass/reject writes snapshot and compare source/kind with Arabic/English, and active-review/salvage callers use the same helper. Every verdict-consuming maintenance path must conditionally write against its complete reviewed snapshot; a mismatch retries or skips without overwriting the concurrent edit, and an all-miss salvage batch must explicitly end its SQLite write transaction. Never interpolate free-form provenance or manually stamp a pass.
- **No auto-created lemmas from corrections, with one frequency-gated exception** — `correct_mapping()` and flag resolution only use existing DB lemmas. If the correct lemma isn't in the vocabulary, the sentence is rejected/retired. This prevents orphan lemmas that bypass quality gates. **All correction application must go through `apply_corrections()`** in `sentence_validator.py` — the single shared function for the correct_mapping → 3-way check pattern. If corrected mappings remove the stored primary target, repair `Sentence.target_lemma_id` atomically from the uniquely corrected former-target word; preserve multi-target flags, fail closed when the replacement is ambiguous, require that the canonical primary is represented before every fresh verification stamp, and never rewrite historical `ReviewLog` observations. Never duplicate this loop inline; the "fix one site, miss the clones" pattern caused 63 bad corpus sentences (2026-04-16). **Exception (2026-05-13, hardened 2026-07-28)**: `mapping_rescue.py` may create a Lemma when the verifier proposal matches a `FrequencyCoreEntry` row whose `lemma_id IS NULL` — but only via `_try_frequency_gated_proposal()`. Linking the row uses a conditional compare-and-set as the portable cross-worker claim (`FOR UPDATE` alone is insufficient on SQLite); mapping rescue excludes the claimed lemma until `run_quality_gates()` has persisted `gates_completed_at`. An interrupted claim remains invisible and Step G2 heals it later. Proposals without an FCE match are logged and the sentence stays stale. This is the only sanctioned auto-create path; do not generalise it elsewhere without an equivalent vocabulary-driven gate.
- **No words without English gloss — EVER** — Three validation gates: (1) `generate_material_for_word()` rejects sentences where any lemma has empty `gloss_en`. (2) Quran 6-layer fallback pipeline. (3) Frontend cache bypass when cached result has no `gloss_en`. Tests: `test_gloss_coverage.py`.
- **Canonical lemma is the unit of scheduling** — variant forms tracked via `variant_stats_json` but never get independent FSRS cards or `UserLemmaKnowledge` rows. **Multi-hop chain resolution**: variant chains (A->B->C) are followed to the root canonical everywhere. Bug fix (2026-03-23): single-hop resolution caused variants to be introduced despite root canonical being known. Bug fix (2026-05-06): 36 variant ULKs accumulated in prod because `start_acquisition()` and direct `db.add(UserLemmaKnowledge(...))` sites bypassed the redirect — review credit went to canonical (correct) but variant's own box never advanced, so the same sentence kept reappearing as a "Rescue" card forever. Now enforced via `app/services/canonical_resolution.py`: `start_acquisition()`, `introduce_word()`, `book_import_service`, `ocr_service`, and the `build_session()` scheduler all redirect via `resolve_canonical_lemma_id` / `resolve_canonical_via_map` before any ULK creation or due-list inclusion. **When adding a new ULK-creation path, redirect at function entry — don't trust callers.**
- **Exact-form intervention may select context, never create a form schedule** — `__exact_surface_v1` can reserve at most one already-due reading sentence for the canonical lemma and failed normalized surface. It must not create/advance a card, change the learner's Hard rating, operate in listening/acquisition mode, reuse the trigger sentence, overlap unresolved episodes on one lemma, or compare arms only among exact-form deliveries; preserve the any-form intention-to-treat endpoint and undo integration. The corrective `__form_recovery_v1` ledger is separate: it may prefer at most one already-eligible due-bearing sentence with the recovery form as collateral, but likewise never creates a card/due state or expands a session.
- **Form/tashkeel scheduling protection requires protocol-v3 complete-token proof** — v3 records every exact `SentenceWord`, actual initial/front/back tashkeel exposure, product rating, and optional red/yellow causes. `form_recovery_v1` is the only scheduler protection: on partial reading reviews, every mapped occurrence must validate and every failing token must contain only a structurally meaningful `unfamiliar_form` and/or genuine initially-hidden `missing_tashkeel`. Keep product rating 1/2 but leave the event outside canonical seen/correct counters; apply FSRS Hard or acquisition same-box, exclude the protected row from canonical failure signals, and require two later green tokens from distinct sentences. Any ambiguous, missing, retrieval-lapse, mixed-up, or whole-card evidence is not protected. `mixed_up_total_lapse_v1` is the cause-specific inverse: yellow + validated `mixed_up` preserves product rating 2 and confusion evidence but applies total-lapse scheduling (established assisted FSRS Again; acquisition effective rating 1 / Box 1 reset), even when a form cause is also present; a named confusor is optional. Do not widen either mapping without a new versioned experiment-log entry. Clean exposure-only readings credit open form episodes without any ReviewLog or FSRS change (2026-12-18); paper-page findings (`scripts/log_page_findings.py`) open episodes, never whole-word misses. Analyses must include successful unvocalized tokens as the denominator and must not infer historical visibility from `show_tashkeel`.
- **Active story is not primary curriculum** — an imported story receives `_TIER_STORY_IMPORTED` only with `Story.metadata_json.curriculum_role='primary'`. `status='active'` means reader-visible and must not by itself redirect high-priority intake. Do not mark a story primary without an explicit learner target and a mapping/readiness review.
- **Verification failure != success** — `verify_and_correct_mappings_llm()` returns `None` on LLM failure (distinct from `[]` = verified OK). `batch_verify_sentences(..., return_invalid_rows=True)` keeps top-level/cardinality/index-ownership failures batch-fatal but returns an explicit `invalid_reason` marker for semantic failures attributable to one trustworthy row. Every opt-in caller must explicitly skip/retry that marker; it is never a clean verdict. Callers discard/skip sentences that can't be verified.
- **Be conservative with ElevenLabs TTS** — costs real money. Only generate for sentences that will be shown. Story audio is more expensive — only generate when requested or via cron.
- **Always prefer Claude CLI (`claude -p`) for LLM tasks** — Claude CLI is free via Max plan and is the primary LLM backend. When designing new LLM-powered features or scripts: (1) Default to `claude -p` via `generate_completion()` in `llm.py` — don't reach for API keys. (2) Design multi-step workflows that leverage Claude's reasoning, not just one-shot prompts. Feed context (vocabulary files, validation results, previous attempts) so Claude can self-correct. Use `generate_with_tools()` for agentic sessions where Claude reads files and runs validation in a loop. (3) Batch related items into single calls — 15 words in one prompt beats 15 separate calls (4s/word vs 30s/word, proven in sentence generation). (4) Only use Anthropic API directly for latency-sensitive user-facing paths (currently: `/api/chat/ask`). The ~2-3s CLI startup overhead is unacceptable for interactive UX but irrelevant for background/batch work. (5) Exception: Gemini for vision/OCR only. API fallback chain (see above) only when CLI unavailable.

## Critical Rules for All Agents

### 1. IDEAS.md — Always Update
The file `IDEAS.md` is the master record of ALL project ideas. Read at start of work, add new ideas discovered during development, never remove ideas.

### 2. Interaction Logging — Log Everything
Every user interaction must be logged. Append-only JSONL files (`data/logs/interactions_YYYY-MM-DD.jsonl`). Schema:
```json
{"ts": "ISO8601", "event": "review", "lemma_id": 42, "rating": 3, "response_ms": 2100, "context": "sentence_id:17", "session_id": "abc123"}
```

Events of note:
- `session_start` — fired by `/api/review/next-sentences` when `prefetch=False`. Carries `total_due_words`, `covered_due_words`, `sentence_count`. Use to audit session size.
- `card_shown` — fired by the frontend whenever a card transitions onto the user's screen (intro / sentence / verse / reintro / grammar / wrapup / progress). Carries `card_type`, `session_id`, `lemma_id`/`sentence_id`, `card_index`, `total_cards`. Lets the analyzer reconstruct the exact card sequence the user experienced — invisible to ack-only events when cards are auto-skipped, re-rendered, or replaced by a background prefetch.
- `sentence_review` / `experiment_intro_shown` / `auto_introduce` / `word_graduated` / `leech_suspended` — ack-driven; fire on user action. `sentence_review` carries `parent_card_type` (`"passage"`/`"sentence"`/`"wrapup"`, added 2026-05-13) plus word-evidence protocol/count/saved summaries (2026-07-27); exact token-level surface/tashkeel/cause evidence lives in `word_review_evidence`.

### 3. Testability — Claude Must Be Able to Test Everything
- All logic in the API, never in the UI. Every service has pytest tests, every endpoint testable with curl.
- Web preview via `npx expo start --web`. Mock data in `frontend/lib/mock-data.ts`.

### 4. Skills — Generate and Update
Create reusable Claude Code skills (`.claude/skills/`) for common operations.

### 5. Experiment Tracking — Document Everything
- `docs/scheduling-system.md`: Update on ANY scheduling change
- `research/experiment-log.md`: Add entry BEFORE algorithm changes
- `research/experiment-log.md` is **append-only** — NEVER delete existing entries. New entries go at the top, directly **below the `ENTRIES (newest first)` marker** (i.e. after the header + the `📑 Index by area`, never above the index). When an entry becomes the definitive reference for an area, add/update its line in that index.
- `research/research-hub.html`: Update when adding new research documents (add doc-row entry in appropriate category section)
- `research/README.md`: Update when adding new research documents
- `research/analysis-YYYY-MM-DD.md`: Save analysis findings
- **All reports and analysis HTML pages go inside the repo** (in `research/`), not in external dirs like `~/.agent/diagrams/`. Link them from the experiment log entry that prompted them.
- **Update `CLAUDE.md` itself and `docs/` after EVERY change** — new/renamed services, endpoints, scripts, tables, constants, architecture. Stale docs are the user's #1 documented frustration (complained 15+ times). Do this proactively, without being asked.

### 6. Git Diff Discipline — Prevent Silent Reverts
**CRITICAL**: Before every commit, run `git diff --stat HEAD` and review what changed. Watch for:
- **Append-only files shrinking** (`experiment-log.md`, `IDEAS.md`) — this means entries were deleted. NEVER acceptable.
- **Large service files with net deletions** — if `sentence_selector.py` or similar core files show significant line removals, verify those removals are intentional, not regressions.
- **Schema files losing fields** — if `schemas.py` or `types.ts` show removed fields, verify the backend doesn't still compute them.
- **When replacing/rewriting a file**, always diff the old version against the new one to check nothing was lost: `git diff HEAD -- path/to/file`
- **Bundled commits are dangerous** — if a commit touches >5 files across different features, split it or review each file's diff individually.

### 7. Branch Workflow for Non-Trivial Changes — Self-Review Gate
**The user does not review PRs — Claude owns self-review end-to-end.** Do NOT pause after opening a PR to ask the user to review; do NOT ask for approval to merge. Self-review and merge yourself.

For changes that touch core algorithm files (`sentence_selector.py`, `session_builder`, `fsrs_service.py`, `acquisition_service.py`) or modify >3 files:
1. Create a branch: `git checkout -b sh/<feature-name>`
2. Make changes and commit on the branch
3. Push main first if there are unpushed commits on main, so the PR diff is scoped to just the new work
4. Create a PR: `gh pr create --title "..." --body "..."`
5. **Self-review the PR diff** by reading the actual diff (`gh pr diff <N>`) — not just the stats. Verify:
   - No unintended deletions in append-only files (`experiment-log.md`, `IDEAS.md`)
   - No features silently removed from large files
   - No schema fields lost that the backend still computes
   - Net line counts make sense (a "feature addition" shouldn't have large net deletions)
   - Logic equivalence in refactors (trace through the new code vs old behavior)
6. If the self-review passes, merge immediately: `gh pr merge <N> --squash --delete-branch`
7. If issues found, fix on the branch, push, and re-review. Never merge with known issues.

After merge: `git checkout main && git pull --ff-only`. Deploy only if the user explicitly asked for it — merging and deploying are separate decisions.

Direct commits to `main` are OK for: documentation-only changes, single-file bug fixes, test additions, and changes the user explicitly asked to deploy immediately.

### 8. Gate Audit on Lifecycle Changes
When changing how words move between states (encountered -> acquiring -> FSRS) or adding new flows that alter word states, **audit every gate and filter that operates on those states**. Gates include: comprehensibility gate (x2), unknown scaffold cap, pipeline backlog gate, focus cohort, variant resolution, intro card filter, listening readiness, function word exclusion. The full gate registry is in `docs/scheduling-system.md` §19.17. Lesson learned: the collateral credit change (2026-03-18) broke sessions because the comprehensibility gate wasn't updated for the new box-1 acquiring words it created.

### 9. Code Style
- Python: type hints, pydantic models for API schemas
- TypeScript: strict mode, functional components
- No test plans or checklists in PR descriptions
- Branch prefix: `sh/` for all GitHub branches
- **Never leak the user's other projects into Alif** — don't put paths, keys, or details from unrelated projects (tana, polaris, etc.) into Alif docs, scripts, or commit messages. If a borrowed key/config is needed, use it silently; don't document its origin. (The bookifier RUNBOOK link in Reference Docs is a deliberate, sanctioned dependency — this rule is about not introducing *new* cross-project leakage.)

### 10. SQLite Write Lock Discipline — Never Hold During Slow Calls
**CRITICAL**: SQLite WAL mode allows only one writer at a time. `db.flush()` and `db.add()`+autoflush acquire the write lock, which is held until `db.commit()` or `db.rollback()`. If an LLM call (5-90s), TTS call, or any network I/O runs between flush and commit, **every other writer in the app blocks for that duration**, causing "database is locked" errors.

**Required pattern** for any function that does both DB writes and slow external calls:
```
Phase 1: Read — query DB, collect data, close/commit session
Phase 2: Slow work — LLM calls, TTS, network I/O (no DB session dirty)
Phase 3: Write — open/reuse session, write results, commit (milliseconds)
```

**Checklist when writing new code:**
- `db.flush()` must NEVER be followed by an LLM/network call before `db.commit()`
- Functions receiving a `db` parameter must not make LLM calls while the session has dirty state
- Autoflush counts as flush — **any `db.query(...)` in SQLAlchemy triggers autoflush**, so a dirty-session + query + LLM-call sequence holds the lock through the LLM call just as surely as an explicit flush. Commit before the query if the next step is slow.
- Background tasks (`BackgroundTasks.add_task`) must not receive the request's `db` session
- Long-running scripts must commit between steps, not hold one session for the entire run
- Loops that do "write → LLM → write" per iteration must `db.commit()` at the end of each iteration, not at the end of the loop — one iteration's dirty state autoflushes at the next iteration's query
- Non-critical writes (cache updates, counts) should use try/except with rollback so lock contention doesn't crash read endpoints
- Functions that mix LLM + DB writes: prefer splitting into `validate_*(db, ...)` (LLM + read-only queries, returns validated data) + `write_*(db, ...)` (pure DB write) so callers can run validate-all → write-all, keeping the lock released during validation. See `validate_multi_target_sentence` / `write_multi_target_sentence` in `material_generator.py`.

**Past incidents**:
- 2026-03-29: `store_multi_target_sentence` held write lock 30-60s during LLM verification (broke OCR uploads). `_import_unknown_words` held lock during batch translation. Chat endpoint held session during 15s LLM call.
- 2026-04-17: 2-hour `update_material.py` hang + `sqlite3.OperationalError: database is locked` in web backend. Four sites fixed: `store_multi_target_sentence` split into `validate_multi_target_sentence` + `write_multi_target_sentence`; `enrich_corpus_sentences`, `create_book_sentences`, and `_verify_new_story_mappings` got per-iteration `db.commit()`. The recurrence despite the 2026-03-29 fix was because the dirty-session-before-query-autoflush path wasn't as obvious as explicit `db.flush()`; checklist above now calls it out.

### 11. Frontend-Backend Type Sync — Verify at Runtime Boundaries
TypeScript types (`frontend/lib/types.ts`) can declare fields the backend never sends. `tsc` passes because the types are structurally valid, but `.field.map()` crashes at runtime when `field` is `undefined`. When changing backend response schemas:
- Check that `schemas.py` Pydantic models match `types.ts` TypeScript interfaces
- If removing or renaming a backend field, grep for it in `frontend/`
- Frontend mock data (`frontend/lib/mock-data.ts`) must also stay in sync

### 12. Commit Incrementally in Long Sessions
5+ sessions lost significant work because uncommitted changes were lost during context compression or git operations. For any session touching >2 files:
- Commit working intermediate states (even if not deploy-ready) — you can squash later
- Never `git stash` and continue other work — the stash will be forgotten
- Never `git reset --hard` to debug — use `git stash` + `git stash pop` or a branch

### 13. Fallback Chains Can Silently Mask Failures
The LLM fallback chain (CLI Sonnet -> CLI Haiku -> API Haiku) and model routing mean failures in the primary model silently degrade to a weaker model. This masked the CLI JSON parsing bug for weeks (1,225 wasted calls) and the un-deployed migration for 3 days (3,600+ wasted Gemini calls). When debugging quality issues:
- Check LLM call logs: `ssh alif "ls -la /opt/alif/backend/data/logs/llm_calls_*.jsonl | tail -3"` then inspect which models are actually being used
- A high rate of fallback calls means the primary model is failing silently

### 14. Investigation Discipline in Iterated Areas
Before proposing any fix in an area with a long change history (generation pipeline, FSRS scheduling, sentence selector, lemma quality, validator), the first three reads are mandatory — not aspirational:
- `git log --since="3 months ago" --oneline -- <file>`
- `grep -i <topic> IDEAS.md docs/scripts-catalog.md research/experiment-log.md`
- `ls backend/scripts/ | grep -i <related-keyword>`

If a file has 10+ commits in the last 3 months, the most likely shape of an issue is "previous fix didn't fully close" or "operational gap (script exists, isn't being run)" — not "new bug." Skipping these has produced re-proposals of already-tried fixes (~5 documented occurrences). Confirming "this looks new" before going further is cheap; re-doing rejected work is expensive. The 2026-05-03 generation-pipeline investigation re-proposed weakening the `same_lemma` rejection (load-bearing per 4 prior commits + a docstring guard) before catching itself.

## Key Backend Files
- `backend/app/models.py` — SQLAlchemy models (see `docs/data-model.md`)
- `backend/app/schemas.py` — Pydantic request/response models
- `backend/app/routers/` — API routes (see `docs/api-reference.md`)
- `backend/app/services/` — All services (see `docs/backend-services.md`)
- `backend/scripts/` — All scripts (see `docs/scripts-catalog.md`)

## Testing
```bash
cd backend && python3 -m pytest -n 4     # fast suite on 4 workers (~30 s; ~75 s without -n)
cd backend && python3 -m pytest tests/test_x.py   # while iterating: only the files you touched
cd backend && python3 -m pytest -m slow  # slow tests only (real LLM calls, ~40 min)
cd backend && python3 -m pytest -m ''    # all tests
cd frontend && npm test
```

While iterating, run the test files for the code you changed; run the full suite once before committing.
If it fails in tests you did not touch, check `main` before investigating: it may be another session's work.

Writing tests: a test must fail on a regression and only on one. Do not add tests that assert removed code
stays removed, mock the function under test, restate what the type system guarantees, or copy the
implementation's current output as the expected value. Test behaviour callers see, not private state or
call order. Patch out retry sleeps. The tests behind the Hard Invariants are deliberate guards: never
delete or loosen them to make a change pass.

**The fast suite is hermetic** (`backend/tests/provider_guard.py`, installed by `conftest.py` before the app is imported). It blanks provider credentials in the environment and in `settings` (so `backend/.env` keys are ignored), replaces the Claude CLI (limbic), Codex CLI and litellm runners with stubs that raise each runner's own failure type, and disables provider-bound daemon threads via `app/services/background_threads.py`. A backstop refuses `claude`/`codex` spawns and non-loopback network; any backstop hit fails the run and names the test, because it means a provider path bypassed the runner stubs — extend the guard rather than mocking around it. Tests marked `slow` lift the guard and get real credentials back. Use the `provider_guard` fixture to assert on refused calls; set `ALIF_TEST_PROVIDER_LOG=<file.jsonl>` to log every refusal.

### Simulation Framework
End-to-end simulation of multi-day learning journeys:
```bash
python3 scripts/simulate_sessions.py --days 30 --profile beginner
```
Profiles: `beginner` (55%), `strong` (85%), `casual` (70%), `intensive` (75%), `calibrated` (80%, from production data). Code: `backend/app/simulation/`.

## Deployment

**Deploy discipline — ALWAYS deploy from `main` (a prod incident on 2026-05-29 came from violating this):**
1. **Merge to `main` first.** Every change ships via PR → squash-merge to `main` → `git push`. Never deploy from a feature branch; never leave prod checked out on one. (On 2026-05-29 prod was silently on an unmerged feature branch incl. a "WIP untested" commit, so a bare `git pull` no-op'd and the restart ran stale code.)
2. **Force the server onto `main` and verify HEAD** — a bare `git pull` on a non-`main` branch merges the wrong upstream or no-ops. Every deploy starts with:
   ```bash
   ssh alif "cd /opt/alif && git checkout main && git pull --ff-only && git log --oneline -1"
   ```
   Confirm the printed HEAD is the commit you just merged before restarting anything.
3. **Verify the effect, not the status line.** `systemctl is-active` reports "active" even when stale code/schema is running. Confirm the real change landed (new column exists via `sqlite3 ... pragma_table_info`, endpoint returns expected data, etc.).
4. **Back up the DB before any data-touching step** (migrations that rewrite rows, backfills): `ssh alif "sqlite3 <db> \".timeout 30000\" \".backup /opt/<app>-backups/<name>_$(date +%Y%m%d_%H%M%S).db\""`. Never `cp` a live WAL database: committed changes still in `-wal` are missed (2026-11-16: a `cp` backup lacked the last minutes of a Pre-read batch).

```bash
# Deploy alif backend (venv + systemd, no Docker)
ssh alif "cd /opt/alif && git checkout main && git pull --ff-only && git log --oneline -1 && cd backend && .venv/bin/pip install -e . --no-deps -q && systemctl restart alif-backend"

# If alif dependencies changed in pyproject.toml:
ssh alif "cd /opt/alif/backend && .venv/bin/pip install -e . -q && systemctl restart alif-backend"

# Deploy POLYGLOT backend (separate systemd service `polyglot-backend` + venv at
# /opt/alif/polyglot/.venv, port 3002). No Alembic — additive schema deltas in
# app/database.py `_ADDITIVE_COLUMN_DELTAS` auto-apply via ensure_schema() on
# startup, so a restart picks up new columns/indexes. Verify the column/effect after.
ssh alif "cd /opt/alif && git checkout main && git pull --ff-only && git log --oneline -1 && systemctl restart polyglot-backend && systemctl is-active polyglot-backend"
# If polyglot dependencies changed: ssh alif "cd /opt/alif/polyglot && .venv/bin/pip install -e . -q && systemctl restart polyglot-backend"

# Deploy frontend — TWO targets since 2026-07-15:
#
# (a) iOS app (primary): standalone EAS "preview" build with expo-updates (OTA).
#     The JS bundle is embedded — the app launches instantly offline, NO Metro
#     dependency. UI changes ship over the air from the local checkout (merge to
#     main + pull first so you publish exactly what's merged):
scripts/publish-ios-update.sh "<what changed>"
#     This wrapper reads the private HTTPS capability from
#     ~/.config/alif/api-capability, verifies the resolved Expo config before
#     publishing, and verifies the published manifest afterward. Never invoke
#     `eas update` directly: a missing ALIF_API_URL produces a broken fail-closed
#     bundle.
#     It also bundles with a cleared Metro cache, refuses a symlinked
#     frontend/node_modules (in a worktree use `cp -cR` from the main checkout),
#     and checks the bundle's route table before upload: a symlinked node_modules
#     plus a stale cache once shipped a bundle with no routes ("No routes found",
#     launch crash + rollback, 2026-11-15). On a launch the app sends new
#     expo-updates error entries to the server as card_type "update_error"
#     (`lib/update-diagnostics.ts`); grep interactions logs for it when an OTA
#     doesn't stick.
#     The phone picks the update up in the background on next launch and applies
#     it the launch after (fallbackToCacheTimeout=0 default). NATIVE changes
#     (new native module, permissions, icon, app.json ios/android keys) do NOT
#     ship via OTA: bump "version" in app.json (runtimeVersion policy is
#     appVersion — the bump is what stops old binaries receiving incompatible JS),
#     then rebuild + reinstall:
#       cd frontend && eas build --platform ios --profile preview
#     Install from the expo.dev build page link on the phone. Ad-hoc profile
#     expires Mar 2027; device UDID already registered.
#
# (b) Web version (+ legacy Expo Go): still the Hetzner Metro dev server.
# NOTE: a bare `systemctl restart alif-expo` keeps Metro's transform cache and can
# serve a STALE bundle (frontend code changes silently don't appear; symptom seen
# 2026-05-25 — a screen showed the wrong language's data though source + backend
# were correct). Clear the Metro cache too, then hard-reload the client:
ssh alif "cd /opt/alif && git checkout main && git pull --ff-only && rm -rf /tmp/metro-* /tmp/haste-map-* /opt/alif/frontend/node_modules/.cache /opt/alif/frontend/.expo && systemctl restart alif-expo"

# Full deploy (alif backend + frontend):
ssh alif "cd /opt/alif && git checkout main && git pull --ff-only && cd backend && .venv/bin/pip install -e . --no-deps -q && systemctl restart alif-backend && rm -rf /tmp/metro-* /tmp/haste-map-* /opt/alif/frontend/node_modules/.cache /opt/alif/frontend/.expo && systemctl restart alif-expo"

# Cron wrapper:
# scripts/deploy.sh links /opt/alif-update-material.sh to deploy/alif-update-material.sh
# from the checked-out Git main. Do not scp cron wrappers to production.

# Web URL (always display after a web deploy):
# http://alifstian.duckdns.org:8081
# iOS: standalone app (EAS preview build + OTA) — exp:// URL no longer used on the phone
```

Server-side config that lives outside the app process (cron wrappers, etc.) is versioned under `deploy/`. The cron wrapper at `/opt/alif-update-material.sh` is the authoritative supply-chain entry for daily intros — it sets `ALIF_RUN_CRON_PREGENERATION=1`, `ALIF_RUN_CRON_LEMMA_ENRICHMENT=1`, `ALIF_FREQ_CORE_INTAKE_MAX_RANK=3000`, `ALIF_FREQ_CORE_INTAKE_LIMIT=10` so the intake script can keep filling the top-frequency lemma pool past rank 1000. Without these, intros silently dry up once you graduate past the easy tier. See `deploy/README.md` and the 2026-05-13 experiment-log entry.

## Server Operations — MUST READ
See `.claude/skills/server-ops.md` for full details. Summary of hard-won rules:

1. **ALL `ssh` commands require `dangerouslyDisableSandbox: true`** — SSH is always blocked by local sandbox. Never try without it.
2. **For remote Python scripts > 2 lines**: write to `/tmp/claude/script.py`, then `scp alif:/tmp/` and run with `ssh alif "cd /opt/alif/backend && PYTHONPATH=/opt/limbic .venv/bin/python3 /tmp/script.py"`.
3. **Read `backend/app/models.py` BEFORE writing DB queries** — Don't guess table/column names. They've caused repeated failures (e.g., `lemma` vs `lemmas`, `query()` vs `get()`).
4. **Check `backend/scripts/` before writing ad-hoc queries** — Existing scripts cover most analytics and maintenance tasks.
5. **One deploy per session** — Get code right locally (tests pass), then deploy once. Multiple deploys waste time and risk inconsistent state.
6. **Push before deploy** — `git push` BEFORE running deploy commands. The deploy does `git pull` on the server — if you haven't pushed, the server pulls stale code. This has failed 5+ times.
7. **`limbic` install on server** — `pyproject.toml` specifies `limbic @ git+https://...` which tries GitHub clone. On server, install from local: `.venv/bin/pip install -e /opt/limbic` first, then `pip install -e . --no-deps` for alif, then remaining deps separately. CPU-only PyTorch: `pip install torch --index-url https://download.pytorch.org/whl/cpu`.
8. **Long-running remote scripts: use nohup** — SSH drops after ~60s idle, causing exit code 255 with no output. Use `nohup ... > /tmp/script.log 2>&1 &` then check the log file later. See `server-ops.md` for pattern.
9. **Backup DB before manual data changes** — `ssh alif "sqlite3 /opt/alif/backend/data/alif.db \".timeout 30000\" \".backup /opt/alif-backups/alif_pre_fix_$(date +%Y%m%d_%H%M%S).db\""` (online backup; `cp` misses WAL contents) then log the action via `scripts/log_activity.py`.

## Periodic Maintenance Checks

Run these every month or two when working on alif. Append a date + result line to each checklist entry below after running.

- **Check forks for upstream-worthy work** — `gh api repos/houshuang/alif/forks --jq '.[] | {full_name, pushed_at, created_at}'` then for each fork: `gh api repos/houshuang/alif/compare/main...OWNER:main --jq '{ahead_by, behind_by}'`. Only forks with `ahead_by > 0` are worth inspecting. A fork where `pushed_at < created_at` has zero new commits. Note: `gh` in the Claude Code sandbox hits TLS error `OSStatus -26276`; use sandbox-disabled bash.
  - 2026-04-24 — 1 fork (`eurunuela/alif`), 0 ahead, 119 behind. Nothing to merge.

## Reading automaticity observation (2026-11-03)

Version-1 sentence `reading_timing` is separate from legacy `response_ms` and
persisted in nullable `SentenceReviewLog.reading_timing_json`. Only server-computed
`eligible=true` is clean timing: correct single-sentence reading, no help or marks,
explicit zero lookup/audio counts, complete validated v3 token evidence, and no
interruption/clock/manual exclusions. Freeze at first reveal; never restart after
a distraction. Timing has no scheduling effects. Named confusion capture covers
red and yellow words since 2026-11-25; a capture keeps the word's own rating and one for an
unmarked word is dropped by the server.
See `docs/review-modes.md` and `research/automaticity-2026-11-03/README.md`.

Reading word help is docked above the answer buttons, outside the sentence scroll.
The card takes the height the sentence leaves (measured), up to 60% of the reading area; it never goes
below the old cap of 32% viewport (max 256pt), counted together with the reason row. Scroll only the card,
preserve independent scrolling and the minimize/restore behavior, and never cover the final lines with an
absolute overlay. Checked at iPhone 16 size (393×759 pt usable) on 2026-11-26.

Dock content (Stack layout, 2026-11-25, `DockWordPanel.tsx`; meanings 2026-11-27): headword + gloss (the sentence's
form on the meta line, parsed as tense · person · number by `form_description.py` when CAMeL is sure), derivation chain, meanings, other forms with glosses, set phrases, root words in two
columns. No row labels, no clitic split, no expand/minimise buttons (grab bar minimises, headword
opens the full card). Chain, meanings, form glosses and phrases come from `Lemma.word_card_json`, written
lazily by `scripts/enrich_word_cards.py` in the material cron (new words first, then open misses) and by
the intake pass for words it introduces; every phrase and meaning example must contain the word. Meanings
(version 2) are listed most common first; with them the headline shows the most common meaning and the
others dimmer, and the intro card shows the same chain, meanings and phrases (`WordCardParts.tsx`). It scrolls inside its height cap rather than growing.
Open richer word details in a tap-dismissable modal, not an expanding inline panel.
Mixed up is a plain toggle; turning it on for a yellow word opens the naming popover.
Reason icons expose hover/focus legends and retain 44pt targets.

Confusion-pair learning (deployed 23 November 2026): see `docs/confusion-learning.md`.
An open pair lesson or manual match holds word checks and automatic batch rollover
until it closes, so changing the sentence session cannot discard pending practice.
`confusion_learning.py` and `/api/confusions` resolve captures, generate checked
contrasts, and retain separate practice/clean-context evidence. Pair exercises
never mutate FSRS; account for teaching exposure in the fragment-followup trial.
Manual ambiguity requires confirmation; “forgot” notes are not lexical pairs.
Reading shows only server-due pairs (2026-11-25): one run per pair per session, one question a run
since 2026-11-29 (with two, the first answer gave away the second), waits of 20 h / 3 / 7 / 21 / 60 d
after clean runs then retired, any error or report resets, at most five new pairs a day (two until
2026-11-27). Do not go back to offering every unresolved pair each session. A wrongly matched pair is
corrected with "Wrong word?" (`/replace`); English text found in several glosses never auto-links.
Lessons show short sound notes for letters heard as one (no dot notes), an optional word-origin line, and
choices without tashkeel unless the two spellings then match. "Mixed up with" search ranks matches by meaning
and by resemblance to the failed word (`rank_confusors`), live in the reading picker. Lessons play each word with the free
Edge voice (`tts.free_generate_and_cache`, `edge-tts`, no ElevenLabs credit, not gated by `ALIF_AUDIO_ENABLED`).
