# API Reference

Full endpoint list. See `backend/app/routers/` for implementation.

## Words
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/words?limit=50&status=learning&category=function&sort=most_seen` | List words with knowledge state. category: function\|names. sort=most_seen orders by times_seen descending. Returns last_ratings (last 8 review ratings for sparkline) and knowledge_score. |
| GET | `/api/words/{id}` | Word detail with review stats + root family + review history + forms_translit + pattern_examples (same-wazn words from touched roots). Returns `source_info` based on `ulk.source` (how the word was introduced to learning: book/story_import/duolingo/textbook_scan) with fallback to `lemma.source` (lexical data origin: wiktionary/avp_a1/etc) for generic ULK sources. |
| POST | `/api/words/{lemma_id}/suspend` | Suspend a word. Resolves canonical, sets ULK `knowledge_state="suspended"`, cascade-deactivates active sentences whose `target_lemma_id` matches the variant or canonical. Optional body `{frequency_rank, source}` is forwarded to the `word_suspended` interaction event for analytics (banner suspends pass `source="rare_word_banner"`). Returns `{lemma_id, canonical_lemma_id, state, previous_state, already_suspended, sentences_deactivated}`. |
| POST | `/api/words/{lemma_id}/unsuspend` | Reactivate a suspended word with fresh FSRS card |

## Review
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/review/next-listening` | Listening-suitable review cards (legacy) |
| GET | `/api/review/next-sentences?limit=10&mode=reading` | Sentence-centric review session (primary). Each item includes `selection_info`, exact selected `due_lemma_ids`, and full `actionable_due_lemma_ids` used by the active four-word density ceiling. The top-level `selection_diagnostics` reports learning-policy version/flag, intro and density limits, breach count, and selection-reason counts for checkpoint analysis. With `prefetch=true`, the build is speculative: it does not create/promote ULKs or consume intro budget, and omits cards requiring cold promotion before display. |
| POST | `/api/review/submit-sentence` | Submit sentence review. Schedulable content lemmas get FSRS/acquisition credit; function words and proper-name lemmas are lookup-only and ignored for scheduling/review credit. Accepts `missed_lemma_ids`, `confused_lemma_ids`, optional `confusion_candidate_lemma_ids` telemetry from the yellow-tap help panel, and optional `confusion_captures` (array of `{failed_lemma_id, capture_method: 'suggested_pick' \| 'free_text', confused_with_lemma_id?, confused_with_text?, candidates_shown}`) — explicit user-picked confusions persisted to the `confusion_captures` table for later analysis. Reading clients may send `word_evidence_protocol_version=1` plus `word_review_evidence[]`: stable sentence token ID, token rating, exact surface/initial rendering, default and actual front tashkeel state, reveal/toggle state, back visibility, and optional rating-2 cause enums. `rating2_prompt_shown_sentence_word_ids` separately logs which optional cause panels were rendered, including prompts where no cause was chosen. The backend validates word evidence independently, drops stale/malformed evidence without blocking the review, persists valid rows to `word_review_evidence`, and returns `word_evidence_saved`; it never uses the diagnostic payload to change scheduling. Optional `parent_card_type` (`"passage"`/`"sentence"`/`"wrapup"`) tags the review with its parent card so analytics can split passage-internal reviews from standalone ones. |
| POST | `/api/review/undo-sentence` | Undo a sentence review — restores pre-review FSRS state, deletes logs |
| GET | `/api/review/word-lookup/{lemma_id}` | Word detail + root family + forms_translit (computed on-the-fly if not stored) + pattern_examples + etymology_json + `word_card` (chain, form glosses, set phrases, or null) for review lookup |
| GET | `/api/review/confusion-help/{lemma_id}?surface_form=...` | Confusion analysis for "did not recognize" words — morphological decomposition (clitics/forms) + `morphology` `{category, form_key, explanation}` surface→lemma bridge (incl. verb-tense forms the band decomposition can't show) + form-aware visual similarity (surface/form edit distance, rasm, short-verb ranking) + phonetic similarity |
| GET | `/api/review/today` | Cumulative figures for the current UTC day: cards, due/target words seen, words reviewed/correct, new words, moved up, graduated, known (the between-batch Today card) |
| POST | `/api/review/sync` | Bulk sync offline reviews; a new reading review queues the automatic intake pass (`intake_pass`, once per session id) |
| POST | `/api/review/reintro-result` | Acknowledge an informational struggling-word reintro card. Writes interaction telemetry only—no ReviewLog, FSRS rating, acquisition advance, or count mutation. Accepts legacy `remember`/`show_again` queue payloads as acknowledgements. |
| POST | `/api/review/experiment-intro-ack` | Acknowledge experiment intro card was shown (sets `experiment_intro_shown_at` for dedup + rescue cooldown) |
| POST | `/api/review/log-card-shown` | Fire-and-forget: log a `card_shown` interaction event when a card transitions onto the user's screen. Body: `card_type` (intro/sentence/reintro/verse/grammar/wrapup), `session_id`, `lemma_id`, `sentence_id`, `card_index`, `total_cards`, `detail` |
| POST | `/api/review/verse` | Submit Quran verse review: verse_id + rating (got_it/partially/not_yet). Level-based SRS |
| POST | `/api/review/wrap-up` | Wrap-up mini-quiz: word-level recall cards for acquiring + missed words. `WrapUpCardOut` includes `root_id`, `root_family`, `forms_translit`, `pattern_examples`, `etymology_json`, `memory_hooks_json`. With `checkpoint: true` and one missed lemma (the same-day retry) the server assigns the `fragment_retest_v1` arm and the card carries `retest_arm`, `fragment` (`id`, `arabic`, `english`, `transliteration`, `target_surface`; null in the word-card arm or when none is ready) and `extra_support` (the open miss already includes a missed word card; since 2026-11-25 the app shows same-root words on every word card, so this flag no longer changes the display). While the retry-card trial is off the arm is always `word_card`. `GET /api/review/next-sentences` also returns `followup_fragment_cards` (word cards with `fragment` set) for `fragment_followup_v1`; the app answers them through the sentence-review submission with `sentence_id: null`, `review_mode: "fragment"`, `fragment_id` |
| POST | `/api/review/recap` | (Deprecated) Was next-session recap — removed from frontend, redundant with within-session repetition |
| POST | `/api/review/warm-sentences` | Pre-generate sentences for likely next session words (background, returns 202) |
| GET | `/api/review/session-summary/{session_id}` | Per-word journey data plus child-sentence stats and honest activity units: review cards, passage cards, Arabic running words, reviewed-lemma judgments, and red/yellow/green word counts |
| GET | `/api/review/session-end/{session_id}` | Lightweight all-in-one session-end payload: word journeys, card/passage/Arabic-word activity counts, red/yellow/green word outcomes, pipeline counts, speed comparison, today stats, and 7-day retention %. Replaces 3 separate calls to session-summary + analytics + deep-analytics |

## Learn
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/learn/next-words?count=5` | Best next words to introduce |
| POST | `/api/learn/introduce` | Introduce word (create FSRS card + trigger sentence generation) |
| POST | `/api/learn/introduce-batch` | Batch introduce |
| GET | `/api/learn/root-family/{root_id}` | Words from a root with knowledge state |
| POST | `/api/learn/quiz-result` | Submit learn-mode quiz result (unused — quiz removed from UI) |
| POST | `/api/learn/suspend` | Suspend a word (never show again) |
| GET | `/api/learn/sentences/{lemma_id}` | Poll for generated sentence (unused — quiz removed from UI) |
| GET | `/api/learn/sentence-params/{lemma_id}` | Max words + difficulty hint for sentence generation |

## Grammar
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/grammar/features` | All 24 grammar features with categories |
| GET | `/api/grammar/progress` | User's grammar exposure/comfort per feature |
| GET | `/api/grammar/unlocked` | Current tier and unlocked grammar features |
| GET | `/api/grammar/lesson/{key}` | Get grammar lesson content for a feature |
| POST | `/api/grammar/introduce` | Introduce a grammar feature |
| GET | `/api/grammar/confused` | List grammar features causing confusion |

## Stats
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/stats` | Basic stats (total, known, learning, due, `fsrs_reviewed_today`). “Cleared” counts distinct non-acquisition lemmas whose persisted `fsrs_log_json.pre_card.due` was at or before the actual review time; early collateral reviews do not count. |
| GET | `/api/stats/analytics` | Full analytics (pace, CEFR estimate, daily history, daily goal with main/slow maintenance lanes, frequency-core top-N coverage/confidence/unmapped counts and earliest not-yet-introduced core gaps). Also returns `quran_core` — the same `FrequencyCoreProgress` shape computed over rows carrying `islamic_rank`, ordered by Quran frequency (drives the separate "Quran Core" stats card). Also returns `recovery` (`RecoveryStatusOut` — live recovery-gate snapshot from `acquisition_service.recovery_status()`: box1/box2/main-FSRS values + limits, effective intro budget, earn-in progress) and per-day `due_backlog` on `daily_history` entries (max `total_due_words` across that day's `session_start` interaction events; today falls back to the live due count when no session was logged yet). `daily_goal.new_words_target` is the *effective* recovery-gated intro budget (0/8/30), not the static cap; `daily_goal.intake_gated` is true when the budget is reduced. Also returns `debt` (`DebtBreakdownOut`, 2026-07-25): FSRS due stock split urgent (lapsed/learning or stability <7d) / mid (7–30d) / mature (≥30d), `untouched_14d` tail count, and `trend_7d` (today's backlog peak vs ~7 days ago, from session_start snapshots) — drives the stats-panel "Review debt" card. |
| GET | `/api/stats/book-frequency` | Per book-frequency band (500, 1,000, 2,000, 3,000, 5,000): firm, in review, acquiring, suspended, not started, not in Alif, `firm_pct`; `active` says whether `book_frequency_v1` steers scheduling |
| GET | `/api/stats/book-frequency/words` | Words of one band: `from_rank` (default 1), `to_rank` (default 500), optional `state` (`firm`, `in_review`, `acquiring`, `suspended`, `not_started`, `not_in_alif`; omitted = every state except `firm`; unknown value → 422). Returns `{from_rank, to_rank, state, words}` ordered by rank; each word has `rank`, `lemma_id` (null when not in Alif), `lemma_ar` (the list's `lemma_key` when not in Alif), `gloss_en`, `pos`, `count`, `state`. Uses the same classifier as the band counts. Drives the band modal of the stats screen's Book Frequency card |
| GET | `/api/stats/cefr` | CEFR reading level estimate |
| GET | `/api/stats/deep-analytics` | Deep analytics: stability distribution, blended retention 7d/30d, additive `primary_cold_recall_30d` bands (primary non-acquisition reviews split by elapsed gap), state transitions parsed from `pre_knowledge_state`, comprehension 7d/30d, struggling words, root coverage, recent sessions, acquisition pipeline, insights, and `book_coverage` — live token-weighted coverage per committed `data/benchmarks/book_*_tokenmap.json` (see `book_coverage.py` service) with top remaining gap words and the `bookifier` source-cohort funnel. |

## Stories
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/stories` | List all stories |
| GET | `/api/stories/{id}` | Story detail with words. Returns `cold_unknown_count`, `warm_unknown_count`, `reading_readiness_pct` (0.6 partial credit for warm unknowns). |
| GET | `/api/stories/{id}/pretest-words` | Top 5 cold unknown words for pretesting before reading, ordered by token frequency in story. Returns `lemma_id`, `arabic`, `gloss_en`, `root_ar`, `token_frequency`. |
| POST | `/api/stories/generate` | Generate story (LLM) |
| POST | `/api/stories/import` | Import Arabic text as story |
| POST | `/api/stories/{id}/complete` | Complete story (FSRS credit for all words) |
| POST | `/api/stories/{id}/lookup` | Look up word in story |
| GET | `/api/stories/{id}/readiness` | Recalculate readiness |
| POST | `/api/stories/{id}/archive` | Toggle archive (sets/clears archived_at) |
| POST | `/api/stories/{id}/mark-heard` | Increment times_heard for all story words |
| POST | `/api/stories/{id}/generate-audio` | Generate TTS audio (background) |
| GET | `/api/stories/{id}/audio` | Stream story MP3 audio |
| GET | `/api/stories/{id}/pages/{page}` | Read-only bilingual book page detail. Returns server-built passages with exact token positions, aligned English, canonical lemma/full-entry status, the canonical vocalized `lemma_ar` citation form for each mapped token, per-token tashkeel visibility, and exact resume location. |
| POST | `/api/stories/{id}/pages/{page}/complete` | Commit one or two consecutive displayed book passages. Validates the exact token range. `reader_policy="clean"` records untapped lemmas at a Box-2 floor, submits tapped existing lemmas as normal rating-1 misses, fully enriches genuinely new admissions, and permits `dont_learn_token_positions` only while unmapped. `reader_policy="guided"` leaves server-confirmed unintroduced positions inert unless named in `learn_token_positions`, which starts Box 1 without a fabricated miss. Stable `client_review_id` retries are idempotent. |

## Sentences & Analysis
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/sentences/generate` | Generate sentence for a target word |
| POST | `/api/sentences/validate` | Validate sentence against known vocabulary |
| GET | `/api/sentences/{id}/info` | Sentence debug info: metadata, review history, per-word FSRS difficulty |
| POST | `/api/analyze/word` | Analyze word morphology (CAMeL Tools or stub fallback) |
| POST | `/api/analyze/sentence` | Analyze sentence morphology (CAMeL Tools or stub fallback) |

## TTS
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/tts/speak/{text}` | Speech for a word or sentence, cached by text: cached ElevenLabs audio, else ElevenLabs if enabled, else the free Edge voice (logs `tts_request` with `voice`) |
| GET | `/api/tts/voices` | List available TTS voices |
| POST | `/api/tts/generate` | Generate TTS audio (async) |
| POST | `/api/tts/generate-for-sentence` | Generate sentence TTS with slow mode |
| GET | `/api/tts/audio/{cache_key}.mp3` | Serve cached audio file |

## OCR
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/ocr/scan-pages` | Upload textbook page images for OCR word extraction (multipart). Scanned textbook words are saved as `encountered`/new-word candidates with `source="textbook_scan"`; promotion to `acquiring` happens later through the normal daily/recovery intro budget. Legacy `preserve_known` and `start_acquiring` query params are accepted but ignored for learning state. Returns immediately; single background job OCRs pages in parallel, dedupes words across pages, imports in one DB transaction. Response includes detected `textbook_page_number` per page. |
| GET | `/api/ocr/batch/{batch_id}` | Get batch upload status with per-page results (includes `textbook_page_number`) |
| GET | `/api/ocr/uploads` | List recent upload batches with results |
| POST | `/api/ocr/extract-text` | Extract Arabic text from image for story import (synchronous) |

## Roots
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/roots` | List all roots with knowledge stats (total_words, known_words, coverage_pct, has_enrichment). Sorted by total_words desc. |
| GET | `/api/roots/{root_id}` | Root detail with enrichment JSON + derivation tree grouped by wazn pattern. Each word includes knowledge_state, frequency_rank, transliteration. Also returns `showcase_sentences`: reviewable `kind='root_showcase'` sentences focused on this root (via `Sentence.root_focus_id`), each with `arabic_text`, `transliteration`, `english_translation`, and `root_word_count` (# of `is_target_word` words). 404 if not found. |

## Patterns
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/patterns` | List all wazn patterns with word counts, known counts, coverage %, has_enrichment |
| GET | `/api/patterns/{wazn}` | All words with a specific pattern + enrichment JSON, ordered by frequency |
| GET | `/api/patterns/roots/{root_id}/tree` | Full derivation tree for a root, grouped by pattern |

## Discover (external-text vocabulary, Dragoman integration)
External-service integration guide (request/response schemas, flow, CORS, cURL): `docs/discover-api-integration.md`.

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/discover/words` | Given `{text, count, selection?, include_oov?}` of Arabic prose, return up to `count` (≤50) high-value lemmas **not yet in Alif**, each glossed in-context. `selection`: `common_first` (default, MSA-frequency-ranked, "learn next") or `distinctive` (TF-IDF lift — words carrying *this* text, for a glossary). `include_oov=true` keeps out-of-vocab dialect/slang/vulgar words via a conservative clitic-stripped surface fallback (default drops them). Word identity uses the hardened lookup (`build_comprehensive_lemma_lookup`+`lookup_lemma`); CAMeL content analyses are trusted except defective-root backoffs in OOV mode. Proper nouns dropped (gloss LLM decides). Read-only. Each word: `{surface, surface_forms[], lemma_ar, lemma_ar_bare, root, gloss_en, pos, register, dialect, is_proper_noun, transliteration, freq_rank, count_in_text, example_ar, lemma_source}`. |
| POST | `/api/discover/add` | `{lemma_ar_bare, lemma_ar?, gloss_en?, pos?, transliteration?, register?, dialect?, source?}` → find-or-create the canonical lemma and **introduce it immediately**, bypassing `DAILY_INTRO_CAP` (explicit user add). `register`/`dialect` persisted on the Lemma. Quality gates + material generation run in a background task (own session, no write-lock hold). Rejects gloss-less words and proper nouns with `400`. `source` tags the calling consumer on the Lemma row, the ULK, and the `discover_word_added` log (one per Add, new or existing word, with `created`/`state`; named `dragoman_word_added` and logged only on create before 2026-11-15); defaults to `dragoman` when omitted (so other consumers stay distinguishable). **Sense gate (2026-07-21)**: when a gloss is supplied, a bare-form citation match must also pass the fail-closed `_candidate_matches_correction` gloss/POS check; a conflicting same-skeleton homograph (مَلِك "king" vs مَلَك "angel", verb vs masdar) is re-routed to a sense-compatible same-bare sibling or created as a new lemma, with `sense_rerouted_from` set in the response. **Add context (2026-11-18)**: optional `surface`, `context_ar` (the sentence the word was met in) and `snap_id` are stored in `word_add_contexts`; the response carries `context_id`, and a background task (`add_context.verify_add_contexts`, scheduled before gating/material) checks the entry against the sentence: `broader` widens the gloss, `different` is recorded for review. `/add-batch` does the same per word. The Snap app sends the tapped sentence or the chip's example sentence. |
| POST | `/api/discover/add?enrich=true` | Snap's Enrich (2026-11-26): as `/add`, but quality gates, full enrichment and the word card run before the reply (own session). `WordIn.phrase` (`{ar, en}`) is saved with the add context. |
| POST | `/api/discover/lookup/miss` | `{lemma_id, surface?, context?, snap_id?, causes[]}` → reasons a studied word was not recognised on a Snap page (`lookup_miss_v1`). Replaces the tap's reasons; `[]` removes them. Returns `{lemma_id, causes, opens_miss}`; `opens_miss` is true for words in FSRS review, which then get an open missed-word entry. |
| POST | `/api/discover/add-batch` | `{words: [WordIn,...]}` → same as `/add` per word, each committed independently so one failure can't roll back the rest; repeated words in one batch dedupe to a single lemma. Returns `{added: [...], count}`. |
| POST | `/api/discover/snap` | **Snap-to-read** (interactive). Multipart `file` (image, ≤20MB) + query `count` (default 5, ≤50), `selection` (default `common_first`), `include_oov` (default `true`). One synchronous round trip: Gemini Vision OCRs **and** translates the page in a single call (`extract_text_and_translation` in `ocr_service.py`), then the OCR'd Arabic feeds the shared `discover_words_in_text()` path. Returns `{arabic_text, translation_en, sentences, words: [...same shape as /words...], count}`. `sentences` (2026-11-15) is `[{p, ar, en, links: [{ar, en}]}]`: the page as sentence pairs (paragraph number `p`) with Arabic↔English phrase links from the same Gemini call; the backend keeps only links whose Arabic tokens occur in that sentence and whose English words occur in order, and `arabic_text`/`translation_en` are rebuilt from the pairs. Empty when the model returns only the flat shape. DB is read-only here; words are written only when the user taps Add (→ `/add`). `422` if no Arabic found. Powers the frontend `snap.tsx` tab. |
| POST | `/api/preread` | **Pre-read** (2026-11-15). Creates a batch for upcoming book pages; returns the summary `{preread_id, created_at, status, page_count, pages_read, learn_count, shaky_count, error}`. Status: `uploading → reading → analyzing → applying → done` (or `failed`). |
| POST | `/api/preread/{id}/pages` | Multipart `file`: one page photo (≤20MB, ≤40 pages per batch), stored under `data/preread/{id}/` until read. Only while `uploading` (`409` after start). |
| POST | `/api/preread/{id}/start` | Runs the job in the background: Gemini OCR + translation per page (4 in parallel) into `SnapPage` rows, then `preread_service.analyze_pages`, then the words enter acquisition as learner picks (`source="preread"`) and shaky FSRS words are made due now; then quality gates and sentence generation. Idempotent while running; a job with no status change for 15 min can be started again, and pages already read are not read twice. |
| GET | `/api/preread/{id}` | Summary plus `pages: [{page, snap_id, error}]` and `result: {learn, shaky, names, stats}` once done. Each word carries `lemma_ar`, `gloss_en`, `count_in_text`, `first_page`, `importance`, `score`; learn words carry `added`, shaky words `retrievability` and `pulled_forward`. A widened gloss carries `regloss: {from, to}` and `reglossed`; a re-routed homograph carries `sense_from: {lemma_id, lemma_ar, gloss_en}`. `stats` includes `sense_checked`, `reglossed`, `sense_rerouted`, `names_added`. |
| GET | `/api/preread` | Recent batches (not those still uploading), newest first: `{prereads: [summary…]}`. |
| GET | `/api/discover/snaps` | Snap history, newest first: `{snaps: [{snap_id, created_at, preview_en, preview_ar}]}` (`limit` default 30, ≤200). Every `/snap` response saves its page and returns `snap_id`. |
| GET | `/api/discover/snaps/{snap_id}` | One saved Snap page in the `/snap` response shape, with each word's `knowledge_state` refreshed from the learner's current state. `404` if unknown. |
| GET | `/api/discover/snaps/{snap_id}/prematch` | Every word of a saved page, matched and sense-checked in the background after OCR (`services/snap_prematch.py`, 2026-11-26): `{status: "pending"\|"ready"\|"failed", words: {token: {word, sense?}}}`. `word` has the `/lookup` shape, `sense` the `/lookup/sense` shape (absent for words not in the vocabulary); tokens whose check failed are left out. Knowledge states are current. A page without a pass (snapped before 2026-11-26), or whose pass failed 10+ minutes ago, gets one started and reports `pending`. `/snap` starts the pass itself after saving the page. `404` if unknown. |
| POST | `/api/discover/snap` (chips, 2026-11-18) | **Since 2026-11-26 (page first) the chips are not in the response:** `/snap` saves the page and returns it right after OCR with `words: []` and `words_pending: true`; the page pre-match then runs in the background and the chips are picked from its stored answers (`_finish_snap` → `chips_from_prematch`: the word the check settled on, not yet learning, not a name, ranked as before), so a chip agrees with a tap on the same word; the discovery + chip-check path is the fallback when the pre-match failed. `GET /api/discover/snaps/{snap_id}` returns them once stored (`words_pending` false; it also turns false five minutes after the snap if the task never finished). If the page cannot be saved, the chips are computed before the response as before. Suggested words that matched a vocabulary entry are checked against the page in one batched `check_senses` call before the response: a widened gloss is written (compare-and-set), a different word replaces the chip (with `sense_from` = the wrong match) or drops it when the learner already studies it. A chip whose match is a homograph tie (`homograph_candidates`, also returned by `/lookup`) offers its siblings; a chosen sibling replaces the chip the same way. A failed check keeps the chips. |
| GET | `/api/discover/add-checks` | **Added words matched to the wrong entry** (2026-11-18). Unresolved `word_add_contexts` rows with verdict `different`, newest first (max 50): `{items: [{id, source, surface, sentence_ar, created_at, added, proposed}], count}`. `added` is the enrolled entry (DiscoverWord shape with `knowledge_state`); `proposed` is the word the sentence uses, resolved now through `_resolve_different_word` (existing lemma, or `lemma_id: null` for a new one). |
| POST | `/api/discover/add-checks/{id}` | Body `{action: "swap"\|"keep"}`. `keep` records `resolution=kept`. `swap` enrolls the proposed word (introduces the existing lemma, or creates it through `_create_and_introduce`), stores the same sentence for it, and when the original add started the wrong word (`introduced_by_add`) and it is still `acquiring`, returns it to `encountered`; a word the learner already studied is left alone. Schedules the context check and gating/material like `/add`. `409` when already resolved or not `different`. Logs `add_check_resolved`. |
| POST | `/api/discover/lookup/sense` | **Snap lookup sense check** (2026-11-18). Body `{lemma_id, surface, context}`, sent by the client after `/lookup` returns a `lemma_source="database"` match. Runs `lookup_sense.check_lookup_sense`. Returns `{verdict}` with `verdict` ∈ `fits`/`broader`/`different`/`name`/`null` (check failed). `broader` writes the widened gloss through `preread_service.regloss` (only when the gloss gate approves it; compare-and-set on the old gloss; hooks kept) and adds `{gloss_en, gloss_from, written}`. `different` adds `word` (DiscoverWord shape): an existing sense-compatible lemma (`lemma_source="sense_check_existing"`, with `knowledge_state`) or a proposal for `/add` (`lemma_source="sense_check_new"`, `lemma_id: null`). When the surface is a homograph tie owned by `lemma_id`, the same-spelling siblings are offered to the check; a chosen sibling comes back as `verdict="different"`, `sibling: true`, `word.lemma_source="homograph_sibling"` (2026-11-18). Logs `discover_lookup_sense` (with `sibling`, `candidate_ids`). |
| POST | `/api/discover/lookup` | **Snap tap-a-word** (logs `discover_lookup` with the surface, sentence and matched lemma since 2026-11-18). Body `{word, context?}`: one surface from a snapped page plus its sentence. Runs `discover_words_in_text(..., include_learning=True, include_oov=True, context=...)`, so known and learning words are glossed too. Returns `{word: {...same shape as /words..., lemma_id, knowledge_state} | null}`; `null` for function words and unresolved tokens. `/words` and `/snap` results also carry `lemma_id` and `knowledge_state`. `/add` with `source="snap"` is a learner pick: it enters acquisition outside the daily/recovery budget. When `/add` puts an existing lemma into acquisition, a background task tops up its reviewable sentences to `MIN_SENTENCES_PER_WORD` (`_ensure_material`); new lemmas go through `_gate_and_generate` (quality gates + material). |

## Settings
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/settings/tashkeel` | Get tashkeel (diacritics) fading settings: `{mode, stability_threshold}` |
| PUT | `/api/settings/tashkeel` | Update tashkeel settings. mode: always/fade/never. stability_threshold: 1.0-365.0 |

## Other
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/import/duolingo` | Run Duolingo import |
| POST | `/api/flags` | Flag content for LLM re-evaluation (deduped: returns existing if pending) |
| GET | `/api/flags` | List content flags (optional ?status= filter) |
| GET | `/api/activity` | Recent activity log entries |
| POST | `/api/chat/ask` | Ask AI a question (with learning context) |
| GET | `/api/chat/conversations` | List conversation summaries |
| GET | `/api/chat/conversations/{id}` | Full conversation messages |

## Supported chapter reader

- `GET /api/books/chapters` — Versioned content, bounded word reminders, paired paragraphs and contextual token glosses.
- `POST /api/books/chapters/events` — Retry-safe reading/feedback journal; no vocabulary credit.
- `POST /api/books/chapters/voice` — Bounded base64 audio plus feedback event; stores a private voice note.
- `GET /api/books/chapters/voice/{event_id}` — Retrieve a saved voice note through the existing private API.

Payloads, offline behavior and release constraints: [supported-reading-chapters.md](supported-reading-chapters.md).


### Automatic attention v2 (2026-09-19)

PUT /api/words/{lemma_id}/attention now returns 410 for legacy clients: priorities are automatic. GET word detail retains attention_disposition and attention_reason for diagnostics. Fresh non-prefetch sessions reconcile eligibility before building; prefetch is read-only. External discover adds stage novel vocabulary for automatic evaluation, and acquisition retains its recovery/daily cap.

## Parallel reading journal

`POST /api/books/parallel/events` accepts version-1 and version-2 parallel-reading events with
`client_event_id`, `reader_id`, `text_id`, `paragraph_id`, timezone-aware
`occurred_at`, `kind`, `support`, `revealed`, `all`, `vowels`, `size`, `reread` and
`completed`. Clue actions include `clue_id`; edition-two word actions include exact `token_id`
and actual clicked `paragraph_id`, and display actions specify `panel` (appearance
or phrases). Edition two additionally accepts `support=en`; optional reflection uses `effort`.
Returns `recorded` or `duplicate`; invalid identities and conflicting event IDs
return 422. Writes experiment evidence only, without vocabulary/review credit.
Content is bundled; see `parallel-reading.md`.

## Grammar checks

Scheduling-inert grammar practice (`app/routers/grammar_checks.py`, `app/services/grammar_checks.py`).

- `GET /api/grammar-checks/next?limit=10&category=number|comparative|person|role|tense&exclude=<id>…` returns `{items}`; each item `{item_id, category, kind: word|sentence, arabic (vowelled), display (shown text when set; otherwise strip the marks), options[4], answer_index, note (lines separated by a newline), contrasts (per option, the Arabic that would say it; null for the answer and for items without them)}`. Never-answered items come first, then items last answered wrong, then the longest unseen; categories alternate. With `due=true` (the cards between sentences) items resting after a right answer are left out: right once rests 20 hours, right twice in a row 30 days. With `grouped=true` (the page's mode) open items come one category at a time and items last answered right follow.
- `POST /api/grammar-checks/answer` `{item_id, chosen_index, response_ms?, tashkeel_shown?, client_answer_id?}` returns `{is_correct, answer_index, duplicate}` and logs a `grammar_check` interaction. Writes `grammar_check_answers` only.
- `POST /api/grammar-checks/answer/undo` `{client_answer_id}` deletes that answer (a wrong key); the item counts as unanswered again. Returns `{removed}`.
- `GET /api/grammar-checks/export` returns `{answers}`: every answer with its item's Arabic, the chosen and the correct option, time and tashkeel state. The page's "Copy results" button uses it.
- `GET /api/grammar-checks/summary` returns per category `{items, answered, first_correct, wrong_now}`, plus `guides`: per category, the short lines the page shows before that category's first item.
- `GET /api/grammar-checks/page` serves the test page (`app/routers/grammar_checks_page.html`); it calls the three endpoints with relative URLs.

## Listening Ladder

Scheduling-inert listening practice (`app/routers/listening_ladder.py`, `app/services/listening_ladder.py`).

- `GET /api/listening-ladder/next?limit=5&exclude=<id>…` returns `{theta, target_difficulty, supply_near_level, cards}`; each card `{item_id, arabic_text, english_text, words[{surface, lemma_id}], rate, difficulty, predicted_p, audio_url}`, the item × speech-rate pairs nearest 80% predicted understood by ear, easiest first.
- `GET /api/listening-ladder/audio/{item_id}?rate=-30|-20|-10|0&style=full|spoken` returns free Edge speech (Zariyah) at that rate, cached by text and rate; `spoken` drops case endings on content words (`listening_ladder.spoken_text`). Cards carry `style` and `slot_target`; reviews send `style` back.
- `POST /api/listening-ladder/review` `{item_id, outcome: ear|ear_checked|partial|text|none|too_hard, rate, replays, missed_lemma_ids, response_ms, client_review_id, style, odd_sound}` stores a `listening_reviews` row with the feature vector and prediction, moves the level, and returns `{theta, duplicate}`. A repeated `client_review_id` is ignored. `too_hard` (not understood even when reading) retires the item and leaves the level unchanged. `odd_sound: true` flags the clip for `scripts/check_odd_sounds.py` and changes nothing else. Logs `listening_ladder_review`.
- `GET /api/listening-ladder/stats` returns `{theta, reviews, today, by_ear_recent, items}`.

## Dialect Lines

- `GET /api/dialect` returns `{sources, lines, expressions}` from `data/dialect/lines.json`, with `hard` added to each line.
- `GET /api/dialect/audio/{source_id}` streams the source's MP3/M4A with HTTP Range support.
- `POST /api/dialect/lines/{line_id}/event` records `{event: "play" | "arabic" | "english"}` or `{event: "hard", hard}` and returns `{line_id, hard}`. Events log as `dialect_play`, `dialect_arabic`, `dialect_english` and `dialect_hard`.

## Dialect listening clips

- `GET /api/clips` returns `{clips, core}`. Each clip has its timed `lines` and `progress` (`stage`, `pass_count`, `retest_due`, `next_check_at`).
- `GET /api/clips/{clip_id}/video` streams the MP4 with HTTP Range support.
- `POST /api/clips/{clip_id}/event` records `{event: "stage", stage}`, `{event: "blind_rating", rating}` or `{event: "pass"}`. A pass schedules the next check after 1, 3, 7, 21, then 60 days. Events log as `clip_stage`, `clip_blind_rating` and `clip_pass`.

### Sentence reading timing

`POST /api/review/submit-sentence` and sentence entries in `/api/review/sync`
accept optional `reading_timing: {version: 1, elapsed_ms: integer|null,
exclusions: string[]}`. Client exclusions are `manual`, `background`, `navigation`,
`clock_gap`, `clock_error`, `assistance`, `marked_word`, or `not_started`.
For clean eligibility send explicit `lookup_count: 0`, `audio_play_count: 0`,
`parent_card_type: "sentence"`, and complete validated protocol-v3 token evidence.
The server stores the observation with its own `eligible` decision and additional
contradiction/missing-evidence exclusions in `sentence_review_log.reading_timing_json`.
Legacy `response_ms`, review ratings and scheduling retain their meaning; old
clients need no new fields. Unknown/malformed timing in a queued sync review is
recorded as excluded without discarding the underlying review.

## Walk episodes (under `/api/podcasts`, 2026-11-21)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/podcasts/feed.xml?base=<private API prefix>` | RSS feed of walk and bridge episodes for a podcast app, newest first. `base` must be an https URL on the request's host; the backend cannot see the private path prefix, so the caller supplies it and enclosure URLs are built from it. |
| POST | `/api/podcasts/feedback/{filename}` | Body `{"rating": "easy" | "right" | "hard"}`. Stores the rating in the episode metadata and moves the firm-word threshold one step (14/30/60/120/240 days); changing a rating applies only the difference. Returns `{filename, feedback, firm_days}`. |
| GET | `/api/podcasts/walk` | `{firm_days, queue, current_topic, will_generate, reason}`. |
| POST | `/api/podcasts/walk/topics` | Body `{"title", "notes"?}`; appends to the topic queue; returns the status object. |
| DELETE | `/api/podcasts/walk/topics/{index}` | Removes a queued topic; returns the status object. |

`GET /api/podcasts` items now include `feedback`.

### Confusion-pair learning (deployed 2026-11-23)

`GET /api/confusions` lists confirmed pairs, checked lessons, computed progress
and unresolved manual captures. `POST /api/confusions/refresh` performs idempotent
intake; `GET /api/confusions/search?q=...&failed_lemma_id=...` retrieves existing vocabulary choices, ranked by meaning and, with the failed word given, by resemblance to it (`rank_confusors`).
`POST /api/confusions/captures/{id}/confirm` accepts `{lemma_id: number|null}`;
null marks a non-word forgetting note. `POST /api/confusions/{id}/replace` takes
`{replace_lemma_id, with_lemma_id}` and moves the pair's reports to (other member,
new word), returning the library plus `pair_id`. `GET /api/confusions/{id}/audio/{lemma_id}`
returns the member word as MP3 from the free Edge voice (no ElevenLabs credit; not gated by `ALIF_AUDIO_ENABLED`).
Pair views carry `letter_notes` (`{kind: "sound"|"dots", a, b, a_hint, b_hint}`).
`POST /api/confusions/{id}/prepare` queues
bounded checked lesson generation. `POST /api/confusions/{id}/attempts` takes
`{client_attempt_id,session_id,question_index,chosen_lemma_id,assisted,misread?}` and grades
against the stored lesson. `question_index=-1` records unscored teaching exposure.
Replay is idempotent; conflicting replay returns 409. Replaying a wrong answer with
`misread: true` marks it as a misread sentence (422 on a correct answer). See `confusion-learning.md`.
