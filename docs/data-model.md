# Data Model

SQLAlchemy models in `backend/app/models.py`. Pydantic schemas in `backend/app/schemas.py`.

## Core Tables
- `roots` — 3/4 consonant roots: core_meaning, productivity_score, enrichment_json (LLM-generated: etymology_story, cultural_significance, literary_examples, fun_facts, related_roots)
- `pattern_info` — Morphological pattern metadata: wazn (PK, e.g. "fa'il"), wazn_meaning, enrichment_json (LLM-generated: explanation, how_to_recognize, semantic_fields, example_derivations, register_notes, fun_facts, related_patterns)
- `lemmas` — Dictionary forms: root FK, pos, gloss, frequency_rank, cefr_level, grammar_features_json, forms_json, example_ar/en, transliteration, audio_url, canonical_lemma_id (variant FK), source_story_id, word_category (NULL=standard, proper_name, onomatopoeia, practiced_name — a name from a Pre-read batch, scheduled like vocabulary), `function_word_override` (nullable bool: NULL uses the normalized bare-spelling heuristic; False explicitly preserves a content homograph such as أُمّ “mother” versus أم “or”; True is available for an explicit function lemma), thematic_domain, etymology_json, memory_hooks_json, word_card_json (nullable JSON for the reading-dock word panel: derivation chain, form glosses, set phrases; written lazily by `word_card.py`, NULL until a word is processed), wazn (morphological pattern e.g. "fa'il", "maf'ul", "form_2", indexed), wazn_meaning (human-readable pattern description), forms_translit_json (ALA-LC transliteration per forms_json key, e.g. {"present": "yaktub", "plural": "kutub"}), gates_completed_at (timestamp set by `run_quality_gates()` — NULL means ungated, session builder rejects), decomposition_note (nullable JSON audit metadata from lemma-decomposition audit: `{mle_misanalysis: bool, reason, source_artifact, tagged_at, phase}` — stamped by Step 4b+ on orphan compounds whose CAMeL MLE decomposition proved wrong; query: `json_extract(decomposition_note, '$.mle_misanalysis') = 1`), register (NULL=standard MSA; neutral/literary/colloquial/vulgar/clinical — set for words imported from external text via the discover/Bookifier glossary path), dialect (NULL=MSA; msa/gulf/egyptian/levantine/mixed)
- `book_frequency_entries` — Book-text frequency list (`book_frequency_v1`): `rank` by running-text count in BAREC book sources, `lemma_id` (NULL when Alif has no lemma for the word), `lemma_key`, `pos`, `count`, `version`. Built by `scripts/build_book_frequency.py`; steers lanes, attention and intake while non-empty (see `docs/scheduling-system.md`).
- `frequency_core_entries` — Weighted high-frequency curriculum ranks. `core_rank` is a continuous teachable-content rank; `lemma_id` links to an Alif lemma when mapped and stays NULL for honest missing-from-DB gaps. Stores source evidence (`camel_rank/count`, `buckwalter_rank`, `artenten_rank`, `kelly_rank/cefr`, `hindawi_rank`, `news_rank`, `islamic_rank`, `broad_source_count`, `confidence_tier`, `gap_status`, `source_flags_json`) plus display/gloss fields for stats.
- `user_lemma_knowledge` — Per-lemma SRS state: knowledge_state (encountered/acquiring/new/learning/known/lapsed/suspended), fsrs_card_json, times_seen, times_correct, times_heard (passive listening count, incremented by mark-story-heard), total_encounters, `source` (durable learning provenance: study/duolingo/textbook_scan/book/story_import/frequency_core/auto_intro/collateral; historical rows may contain `leech_reintro`), variant_stats_json (diagnostic per-surface seen/missed/confused counts; each entry also stores a `category` — verb_present/verb_other/derived_form/proclitic/enclitic/inflection, from `confusion_service.classify_surface_morphology` — plus `form_key`/`form_label` when the surface matches a `forms_json` form; lets per-form confusion be queried instead of re-decomposed; never an independent scheduling unit), acquisition_box (1/2/3), acquisition_next_due, acquisition_started_at, `acquisition_episode_kind` (`new`/`leech_reintro`, nullable for pre-2026-07-09 rows), entered_acquiring_at (when word entered the current Leitner pipeline episode), graduated_at, leech_suspended_at, leech_count, experiment_group (nullable, `intro_ab_card` for standard card-first acquisition; legacy `textbook_preserve_intro` rows may exist but no longer generate cards), experiment_intro_shown_at (nullable, timestamp when intro card was shown — prevents re-showing)
  - Reserved `variant_stats_json["__exact_surface_v1"]` stores append-oriented exact-form pilot episodes: trigger review/sentences/time, normalized surface and morphology, deterministic arm, expiry/candidate count, first-next-primary any-form endpoint, and different-sentence exact-form endpoint. Only one unresolved episode is admitted per canonical lemma at a time. It is experiment metadata on the canonical ULK, not a form card or independent schedule. Undo removes a deleted trigger or clears endpoints tied to a deleted ReviewLog. General per-surface keys keep their historical hamza-sensitive display spelling; the reserved pilot key carries its own normalized `surface_key`.

## Sentences & Reviews
- `sentences` — Generated/imported: arabic_text (fully diacritized — all pipelines store the voweled form; callers needing plain text strip diacritics at query time), english_translation, transliteration, target_lemma_id, story_id (FK to stories, for book-extracted sentences), source (llm/book/corpus/michel_thomas/tatoeba/manual), times_shown, last_reading_shown_at/last_listening_shown_at, last_reading_comprehension/last_listening_comprehension, is_active, max_word_count, created_at, page_number (for book sentences), mappings_verified_at (nullable DateTime — NULL=never verified, timestamp=when last verified by batch LLM check)
- `sentence_words` — Word breakdown: position, surface_form, lemma_id, is_target_word, grammar_role_json. Proper names should point at a `lemmas.word_category="proper_name"` row rather than a standard content lemma; that keeps them clickable while excluding them from scheduling/review credit.
- `word_fragments` — Two-to-three-word phrases for one word, shown as the scheduled follow-up of a missed word (`fragment_followup_v1`, 2026-11-20; for every miss since the trial ended on 2026-11-25; the same-day retry trial `fragment_retest_v1` that first used them is switched off): `lemma_id` (plain integer, not a foreign key), `arabic_text`, `english_translation`, `transliteration`, `target_surface` (the token to highlight), `times_shown`, `last_shown_at`. Not sentences: never in a session, no `sentence_words`, no sentence credit. Written by `services/word_fragments.py` (migration `d4f6b8c0e2a5`).
- `word_retest_assignments` — Unused while `RETEST_AB_ACTIVE` is False (retry-card trial off since 2026-11-20). One row per (`lemma_id`, `missed_at`) for the fragment A/B: `miss_rating`, `arm` (`fragment`/`word_card`, hash of lemma and miss time), `delivered` (what was shown; `word_card` under `arm=fragment` means no fragment was ready), `fragment_id`, `protocol`. Analyse by `arm` (intention-to-treat).
- `lookup_misses` — Reasons a studied word was not recognised while reading outside review (2026-11-26, `lookup_miss_v1`, migration `dc3e4f5a6b78`): `lemma_id` (canonical, not a foreign key), `source` (`snap`; `page` = printed reading pages since 2026-12-18, which never opens a miss), `surface`, `sentence_ar`, `snap_id`, `causes_json` (`retrieval_lapse`/`mixed_up`/`unfamiliar_form`/`missing_tashkeel`; page rows also `unknown_meaning`), `knowledge_state` at the tap, `opens_miss` (true for known/learning/lapsed words: read by `missed_word_recovery.open_misses()` as a miss; never FSRS or `ReviewLog`). One row per snap, word and sentence; written by `POST /api/discover/lookup/miss`.
- `word_add_contexts` — Where an added word came from (2026-11-18), one row per Snap or pre-read add: `lemma_id` (plain integer, deliberately not a foreign key so merge/deletion scripts need no change; readers resolve the canonical), `source`, `surface` (printed form), `sentence_ar`, `snap_id`, `preread_set_id`, `gloss_at_add`, and the later check: `check_verdict` (`fits`/`broader`/`different`/`name`, NULL until checked), `check_json` (verdict, proposed word, `gloss_from`, `written`, or `via: preread_sense_check`), `checked_at`; `introduced_by_add` (this add started acquisition for the word), `phrase_json` (2026-11-26: the set phrase that gave the sentence its meaning, offered to the word card as attested), `resolution` (`swapped`/`kept` for a `different` row, set from the app) and `resolved_at` (migration `c3e5a7b9d1f4`). Written by `discover._create_and_introduce` and `services/add_context.py`.
- `preread_sets` — Pre-read batches (2026-11-15): `status` (`uploading`/`reading`/`analyzing`/`applying`/`done`/`failed`), `pages_json` (`[{page, image, snap_id, error}]`; the photo is deleted once read), `result_json` (`{learn, shaky, names, stats}`), `error`, `created_at`, `updated_at`, `finished_at`. Written by `routers/preread.py`.
- `lemma_remap_verdicts` — Judged moves of stored word links (2026-11-26, `services/lemma_remap.py`): `old_lemma_id`, `new_lemma_id`, `surface_key` (letters + vowel marks), `approved`, `reason`, `judged_at`; for "neither" verdicts `repair_lemma_ar`, `repair_pos`, `repair_gloss` (the word the judge says it is), `repair_lemma_id` (the existing entry it resolved to, NULL when missing) and `repair_checked_at`; unique per (old, new, surface). Lemma ids are not foreign keys.
- `snap_pages` — Pages read with Snap (2026-11-15): `arabic_text`, `translation_en`, `sentences_json` (sentence pairs with phrase links), `words_json` (the suggested words as returned), `created_at`. No photo is stored. Written by `/api/discover/snap`; read by the Snap history list. `prematch_json` (2026-11-26): every page token matched and sense-checked in the background (`services/snap_prematch.py`): `{status, version, finished_at, seconds, failed_checks, words: {token: {word, sense?}}}`; NULL until the pass runs.
- `review_log` — Review history: rating 1-4, mode, sentence_id, credit_type (primary/collateral; does not change the rating or scheduling credit, but defines primary-only recovery/cold-recall metrics), is_acquisition, was_confused (bool, explicit confusion signal), fsrs_log_json (pre-review snapshots for undo and honest metrics, including `pre_card` and `pre_knowledge_state`).
- `sentence_review_log` — Per-sentence review: comprehension, timing, session_id
- `word_review_evidence` — Immutable protocol-v1 token/presentation evidence for sentence reading reviews. One row per `(client_review_id, sentence_word_id)` snapshots the exact displayed surface, original and canonical lemma IDs, product rating, default/actual front tashkeel state, whether front vowels were ever revealed, front/back toggle counts, whether the answer was revealed, and optional rating-2 causes (`retrieval_lapse`, `mixed_up`, `unfamiliar_form`, `missing_tashkeel`). Multiple occurrences of one canonical lemma remain separate rows while linking to the one canonical `review_log` scheduling event. Rows are diagnostic only: they never create a form schedule or alter primary/collateral credit, and undo deletes them with the parent review.
- `confusion_captures` — User-reported word confusion ground truth (added 2026-05-27). When user marks a word "did not recognize" (yellow), an optional picker appears with algorithmic candidates + a free-text input. Each row: failed_lemma_id, capture_method ('suggested_pick'|'free_text'), confused_with_lemma_id (when picked) OR confused_with_text (when typed), candidates_shown_json (which suggestions were offered — so we can later answer "did the algorithm ever guess right?"), rating (1=missed, 2=recognized only after reveal), and unresolved `resolved_lemma_id`/`resolution_method` columns filled later by Claude-driven analysis batches. Schema designed for accumulating ground-truth without active intervention; first analysis pass will happen after ≥50 captures.

## Grammar
- `grammar_features` — 24 features across 5 categories
- `sentence_grammar_features` — Sentence ↔ grammar junction
- `user_grammar_exposure` — Per-feature: times_seen, times_correct, comfort_score

## Stories & Content
- `stories` — title_ar/en, body_ar/en, transliteration, source (generated/imported/book_ocr), status (active/completed/suspended), readiness_pct, difficulty_level, page_count (for book imports), format_type (standard/long/breakdown/arabic_explanation), archived_at (DateTime nullable — orthogonal to status), audio_filename (MP3 in data/story-audio/), voice_id (ElevenLabs voice used), metadata_json (format-specific data e.g. explanation_ar). `metadata_json.curriculum_role="primary"` is the explicit opt-in that grants an active imported story the strong target-text word-selection tier; `status="active"` alone means reader-visible. API returns page_readiness array (per-page new_words/learned_words/unlocked — counts only words unknown at import time, using acquisition_started_at vs story.created_at), new_total/new_learning (deduplicated story-level counts), and sentences_seen for book_ocr stories.
- `story_words` — Per-token: position, surface_form, lemma_id, gloss_en, is_function_word, name_type. Proper names use `name_type` (`personal`/`place`) plus a proper-name lemma row, count as known/inert for readiness, and should not create tracked `user_lemma_knowledge`.
- `page_uploads` — OCR tracking: batch_id, status, extracted_words_json, new_words, existing_words, textbook_page_number (detected printed page number from OCR)

## Quran
- `quranic_verses` — surah, ayah, surah_name_ar/en, arabic_text (Uthmani tashkeel), english_translation (Sahih International), transliteration. SRS state: next_due, srs_level (0=unseen, 1-7=learning, 8=graduated), last_rating, times_reviewed. lemmatized_at tracks lazy lemmatization. Unique on (surah, ayah). 6236 rows from risan/quran-json CDN.
- `quranic_verse_words` — Per-token: verse_id (FK), position, surface_form, lemma_id (FK nullable), is_function_word. Created by `lemmatize_quran_verses()`.

## System
- `content_flags` — Flagged content: content_type, status (pending/reviewing/fixed/dismissed)
- `activity_log` — System events: event_type, summary, detail_json
- `material_jobs` — Background material-generation queue: kind, status (queued/…), priority, dedupe_key, payload_json, attempts/max_attempts, not_before, lease_owner/lease_until (worker leasing), last_error, result_json, completed_at. Drives async sentence/material generation off the request path.
- `pipeline_snapshots` — Daily acquisition-pipeline state: date (YYYY-MM-DD, unique), box_1_count, box_2_count, box_3_count. One row/day, tracks Leitner-box population over time.
- `variant_decisions` — LLM variant cache: word_bare, base_bare, is_variant, reason
- `chat_messages` — AI conversations: conversation_id, role, content
- `learner_settings` — Singleton row: active_topic, topic_started_at, words_introduced_in_topic, topic_history_json, tashkeel_mode (always/fade/never), tashkeel_stability_threshold (float, default 30.0)

## Supported reading journal

`ReadingPilotEvent` / `reading_pilot_events` stores immutable JSON payloads keyed by `client_event_id`, with a server `received_at`. It holds both the existing `momo-wings` pilot and `library-bridge` chapter events. Chapter voice feedback references content-addressed files in `backend/data/reading-voice/`; those files need backup alongside the DB. These are supported-reading observations, not lemma recall or scheduling evidence. No schema change for chapters; see [supported-reading-chapters.md](supported-reading-chapters.md).


### Reading targets (2026-10-04, novel sprint)

`ReadingTarget` / `reading_targets`: explicit per-text vocabulary commitments (`lemma_id`,
`program` such as `rijal_fi_al_shams` or `everyday_core` (curated everyday words, `scripts/stage_everyday_words.py`), `chapter`, `text_count` = token frequency in that
text, `created_at`, `retired_at`; unique on `(lemma_id, program)`). Migration
`d0f2b4c6e8a1`. Targets are curriculum intent, not memory state: they steer
`select_next_words` (top tier) and keep the word `maintain` in the attention refresh.
They never create cards. Staged by `scripts/novel_sprint_feed.py`; see
`docs/scheduling-system.md` § Novel sprint v1.

### Reading attention v1 (2026-09-19)

UserLemmaKnowledge adds attention_disposition (non-null, default maintain), attention_reason and attention_updated_at. These describe current maintenance eligibility, not memory state. Migration c9e1a3b5d7f0 preserves every existing card and history row.

Automatic attention v2 now manages these existing fields; there is no additional
schema change. Reasons beginning `automatic_attention_v2:` explain the current
decision. Identity-QA parked rows remain excluded. New reading-relevant words can
receive an encountered staging row; reconciliation never changes existing memory
fields. Audit transitions are stored as `activity_log.event_type=automatic_attention`.

## Grammar checks (`grammar_check_items`, `grammar_check_answers`)

`grammar_check_items`: one Arabic word or sentence with four translations that differ in a grammar point. `category` (number, comparative, person, role, tense), `kind` (word/sentence), `arabic_text` (vowelled, unique), `display_text` (what is shown when the bare text alone does not decide the answer), `options_json`, `answer_index`, `note` (shown after a wrong answer; lines separated by a newline), `contrasts_json` (per option, the Arabic that would say it; null for the answer), `words_json` (token check from the import), `batch`, `retired_at`. `grammar_check_answers`: `item_id`, `chosen_index`, `is_correct`, `tashkeel_shown`, `response_ms`, `client_answer_id` (unique, makes a resend harmless). No foreign key to lemmas; nothing here feeds scheduling.

## Listening Ladder (`listening_items`, `listening_reviews`, `listening_state`)

`listening_items`: sentences written for the ladder from well-known words: `arabic_text` (unique), `english_text`, `words_json` (`[{surface, lemma_id, lemma_bare, status: firm|function|name}]`), `features_json` (static difficulty features, `feature_version`), `batch`, `times_heard`, `last_heard_at`, `retired_at`. `listening_reviews`: one row per card: `item_id`, `client_review_id` (unique), `outcome` (ear / ear_checked / partial / text / none), `score`, `rate`, `replays`, `missed_lemma_ids_json`, `theta_before`/`theta_after`, `difficulty`, `predicted_p`, full `features_json` at review time, `response_ms`, `odd_sound` (learner flagged the pronunciation), `odd_sound_check_json` (verdict from `scripts/check_odd_sounds.py`). `listening_state`: one row (id 1) with the learner's level `theta` and review count. None of these link to FSRS, ULK or acquisition.

## DialectLineState (`dialect_line_state`)

Listening state for one Dialect Lines line: `line_id` (primary key, e.g. `layl30-0012`, `eg-<clip id>-03`), `hard`, counters `plays`, `arabic_reveals`, `english_reveals`, and `updated_at`. Lines themselves live in `data/dialect/lines.json`, outside the repo. It has no link to lemmas, FSRS or acquisition.

## ClipProgress (`clip_progress`)

Practice state for one dialect listening clip: `clip_id` (primary key), `stage` (1 Listen, 2 Shadow, 3 Blind, 4 TikTok), `pass_count`, `last_passed_at`, `next_check_at`, `updated_at`. It has no link to lemmas, FSRS or acquisition.

### Sentence reading timing (2026-11-03)

`sentence_review_log.reading_timing_json` is nullable JSON: `{version: 1,
elapsed_ms: number|null, exclusions: string[], eligible: boolean}`. It measures
front reading to first reveal/answer, separately from whole-card `response_ms`.
Eligibility is server-computed; legacy NULL is unknown. Excluded observations
remain auditable, and receipt undo deletes them with the sentence log.
Migration: `f3b5d7e9a1c4`, after `c8e1a3f5b7d9`.

### Confusion-pair learning (deployed 2026-11-23)

Migration `a2d4f6c8b019` adds `confusion_pairs` (unique ordered canonical members,
checked lesson and generation claim), `confusion_links` (one resolution per
capture, with delete cascade for undo), and `confusion_attempts` (idempotent
session/question/choice/assistance/server-grade events). Index -1 is unscored
teaching exposure. Progress is computed from reports and current clean review
evidence rather than a second SRS state. Migration `b1c2d3e4f5a6` adds
`confusion_attempts.misread` (a wrong cloze answer the learner marked as a misread
sentence; left out of progress). See `confusion-learning.md`.
