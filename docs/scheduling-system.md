# Alif Scheduling System — Complete Reference

> This document describes the entire learning pipeline: how words enter the system,
> how they progress through acquisition and long-term retention, how sessions are
> assembled, how reviews are processed, and how supporting systems (leeches, cohorts,
> topics, grammar, listening) interact. It also identifies where the current
> implementation diverges from the research and stated intentions.
>
> **Last updated**: 2026-09-03
> **Canonical location**: `docs/scheduling-system.md`
> **Keep this document up to date with every algorithm change.**

---

## Optional intake sprint (2026-12-27)

Set `ALIF_INTAKE_SPRINT` to an absolute path outside source control in the API and
maintenance job environments. Use a private JSON object with timezone-aware ISO
timestamps `start` (inclusive) and `end` (exclusive), a positive integer `goal` for the
known count and two ordered arrays of positive canonical lemma IDs, `topic` and `reading`.
The normal policy applies if the file is missing or invalid, outside the window, at or
above the goal, or without the novel sprint, book list and frequent intake.

Acceleration requires primary reading evidence over the trailing seven days with
at least 75% success (ratings 3–4), fewer than 550 main FSRS cards due and fewer
than 325 maintained known cards below 80% estimated recall. Cardless entries
are excluded from this risk count. These are reversible checks, cached for at
most the current transaction and clock minute. Remove the file to opt out.

* A healthy sprint allows 16 frequent new starts per UTC day with 55 frequent
  Box 1 places. Reintroduction keeps the normal limits. Recovery budgets become
  2, 6 and 10 at the existing practice thresholds, with the daily accuracy floor
  retained. The ordinary and frequent allowances overlap. Both still count prior
  starts and the existing per-pass limits apply.
* Automatic attention can stage eligible focus words. Identity holds, function
  words, names and quality gates retain their protections. The selector mixes
  frequency, topic, frequency and reading before truncation. Each common word
  gets a 60-rank advantage per known sibling up to three, preserving the first
  thousand band on the first pass. Further words from the same root wait behind
  other common roots. Focus words can overlap bands. Empty queues yield their
  places. Suspended words stay with the existing reintroduction mechanism.
* Focus IDs count toward frequent intake and acquiring order. Reserve 45% of
  sentence slots for acquisition, rounding halves up. Existing missed-word
  priorities, FSRS parameters, graduation rules and speculative-build restrictions
  remain in effect. After the sprint, automatic attention re-evaluates unstarted
  words on refresh. Existing reviews and progress remain intact.

### Reading screen progress

To show the sprint on Arabic Today, session summary and Stats screens, add an optional `tracker` object
to the private sprint file with integers `starting_known` (fixed at the start),
`daily_goal` and `weekly_goal`. The read-only `GET /api/review/sprint` returns null
outside the configured window or without valid tracker settings. The client refreshes
on focus, resume, sync, connectivity changes, undo and every five foreground minutes.
A failed refresh marks an existing in-memory snapshot stale.

Optional `tracker.snapshot_dir` points to completed immutable SQLite backups named
`alif_YYYYMMDD_HHMMSS.db` in UTC. Net gains subtract the known total at the first
snapshot in the midnight minute today and Monday from the current known total.
This includes losses, recoveries and changes outside practice. A missing or unreadable
baseline yields null for that period. Later daytime backups are never substituted.
The process caches successful baseline reads by file path.

During practice the tracker stays hidden. A reading slot can mount, start timing,
play audio and log visibility only after the between-card decision for that session
and index. Grammar and confusion exercises defer that decision until dismissal.
Follow-ups and pending checkpoint requests still take priority over the next slot.

Today and Monday–Sunday counts use UTC and include every primary reading answer,
even misses. A passage has one primary answer. No credit for incidental words, quizzes,
fragments or listening. The weekly total includes the full week even if the sprint
starts midweek. Net pace compares the current known count with linear interpolation
from the baseline to the goal, rounded down to whole words. The remaining daily
average includes the current date in the configured deadline offset. Intake pauses
and early success leave progress visible until the exclusive end.

## Table of Contents

1. [Design Philosophy](#1-design-philosophy)
2. [Word Lifecycle Overview](#2-word-lifecycle-overview)
3. [Entry Points — How Words Enter the System](#3-entry-points)
4. [Phase 1: Encountered](#4-phase-1-encountered)
5. [Phase 2: Acquiring (Leitner 3-Box)](#5-phase-2-acquiring)
6. [Phase 3: FSRS-6 (Long-Term Retention)](#6-phase-3-fsrs-6)
7. [Focus Cohort — Controlling Review Bandwidth](#7-focus-cohort)
8. [Session Building — The Core Algorithm](#8-session-building)
9. [Review Processing — How Ratings Flow](#9-review-processing)
10. [Sentence Pipeline — Generation, Validation, Retirement](#10-sentence-pipeline)
11. [Leech Management](#11-leech-management)
12. [Topical Learning Cycles](#12-topical-learning-cycles)
13. [Grammar Tracking](#13-grammar-tracking)
14. [Listening Mode](#14-listening-mode)
15. [Story Mode & Reading](#15-story-mode)
16. [Learn Mode — Manual Word Introduction](#16-learn-mode)
17. [Offline & Sync](#17-offline--sync)
18. [Key Constants Reference](#18-key-constants-reference)
19. [Divergences: Implementation vs. Research/Intentions](#19-divergences)

---

## 1. Design Philosophy

### North Star Metric

> "The number of words I genuinely know is significantly increasing week over week."

Not review count. Not streak days. Not inflated FSRS stability. Genuine, testable
reading vocabulary growing steadily.

### Core Principles

1. **Sentences always** — Never show bare word flashcards in review. Every review
   card is a sentence. If a due word has no comprehensible sentence, skip the word
   (background generation will create sentences for next session).

2. **Full automation** — The algorithm decides everything: which words to review,
   when to introduce new words, when to suspend leeches, when to reintroduce them.
   The user's only job is to show up and engage honestly with each card.

3. **Reading focus only** — No production/writing exercises. Receptive vocabulary
   through contextual reading comprehension.

4. **Variable session length** — Must handle 3-card micro-sessions (phone pickup) and
   30-card deep sessions (train ride) equally well. Front-load the most valuable cards
   so even a 2-card session is maximally useful.

5. **Comprehensibility gate** — Sentences must be comprehensible (≥70% known content
   words). Showing unreadable sentences wastes time and damages motivation.

### Research Foundation

| Finding | Value | Source |
|---------|-------|--------|
| Encounters needed for stable vocab | 8-12 meaningful | Uchihara 2019 meta-analysis |
| Optimal training accuracy | ~85% | Wilson et al. 2019 (Nature) |
| Within-session retrievals sweet spot | 3 | Nakata 2017 |
| Working memory capacity | ~4 chunks | Cowan 2001 |
| Semantic clustering effect | **Impedes** learning | Tinkham 1993/97 |
| Testing vs. restudying at 1 week | 10% vs 52% forgotten | Karpicke & Roediger 2006 |
| Lexical integration requires | Sleep (overnight) | J. Neuroscience 2013 |
| Arabic text coverage at 95% | ~9,000 lemmas | Masrai & Milton 2016 |
| Leech cards vs normal | ~10x repetitions needed | Hacking Chinese |

---

## 2. Word Lifecycle Overview

```
                    ┌─────────────────────────────────────────────┐
                    │              WORD LIFECYCLE                  │
                    └─────────────────────────────────────────────┘

  ┌──────────┐     ┌──────────────────┐     ┌─────────────────────┐
  │  NEW     │     │  ENCOUNTERED     │     │  ACQUIRING          │
  │          │────>│                  │────>│  Leitner 3-box      │
  │ No ULK   │     │ ULK exists       │     │  Box 1: 4h          │
  │ record    │     │ No FSRS card     │     │  Box 2: 1d          │
  │          │     │ No reviews       │     │  Box 3: 3d          │
  └──────────┘     │ Passive vocab    │     │                     │
                    └──────────────────┘     │ Graduation:         │
                              │              │  box≥3 + seen≥5     │
                              │              │  + accuracy≥60%     │
                     Learn mode /            └────────┬────────────┘
                     Auto-intro                       │
                                              Graduates to FSRS
                                                      │
                                                      ▼
                              ┌──────────────────────────────────┐
                              │         FSRS-6 SCHEDULING         │
                              │                                    │
                              │  ┌──────────┐  ┌────────┐        │
                              │  │ LEARNING │─>│ KNOWN  │        │
                              │  │(initial) │  │(stable)│        │
                              │  └──────────┘  └────┬───┘        │
                              │       ▲             │             │
                              │       │         Lapse (fail)      │
                              │       │             │             │
                              │       │        ┌────▼───┐        │
                              │       └────────│ LAPSED │        │
                              │                └────────┘        │
                              └──────────────────────────────────┘
                                        │              │
                                   Leech detected   Leech reintro
                                   (seen≥5,acc<50%)  (3d/7d/14d)
                                        │              │
                                        ▼              │
                              ┌──────────────┐         │
                              │  SUSPENDED   │─────────┘
                              │  (leech)     │
                              └──────────────┘
```

### Knowledge States in Code

| State | `knowledge_state` | Has FSRS Card? | Has Acquisition Box? | Reviews? |
|-------|-------------------|----------------|----------------------|----------|
| New | *(no ULK record)* | No | No | No |
| Encountered | `"encountered"` | No | No | No |
| Acquiring | `"acquiring"` | No | Yes (1/2/3) | Yes (Leitner) |
| Learning | `"learning"` | Yes | No | Yes (FSRS) |
| Known | `"known"` | Yes | No | Yes (FSRS) |
| Lapsed | `"lapsed"` | Yes | No | Yes (FSRS) |
| Suspended | `"suspended"` | Maybe | No | No |

**State transitions in code**: `fsrs_service.py` line ~135 maps FSRS states. The
stability floor check (line ~140) relabels "known" → "lapsed" if stability < 1.0 day.

---

## 3. Entry Points

Words enter the system through multiple paths. Each path determines the initial
knowledge state:

### 3.1 Learn Mode (Manual Introduction)

**Path**: User picks word in Learn mode → `POST /api/learn/introduce`
**Initial state**: `acquiring` (box 1)
**Source**: `"study"`
**Code**: `word_selector.py:introduce_word()` → `acquisition_service.py:start_acquisition()`

The user sees 5 candidates ranked by the word selection algorithm, picks words to
learn, and each enters acquisition immediately.

### 3.2 Auto-Introduction (After Reviews and During Session Building)

**Path**: `build_session()` detects room for more acquiring words → auto-introduces
**Path since 2026-11-18**: prefetched builds never introduce, and the phone reads sessions from its prefetched queue, so `intake_pass.run_intake_pass()` runs after `/api/review/sync` stores a new reading review (once per session id): `refresh_attention`, then `introduce_reserved_words()` with the reserved-slot gates below (`_reserved_intro_slots`), then `warm_sentence_cache()` if anything was introduced. The words appear in later builds like any acquiring word. The undersized-session fill runs only in fresh (`prefetch=false`) builds.
**Initial state**: `acquiring` (box 1, `due_immediately=True`)
**Source**: `"auto_intro"`
**Code**: `sentence_selector.py:_auto_introduce_words()`

**Gating conditions**:
- **Reserved slots**: `INTRO_RESERVE_FRACTION` (30%) of session slots reserved for introductions, even when due queue exceeds limit. With limit=10, up to 3 slots are available.
- **Daily intro cap and low-energy recovery (2026-09-03)**: All paths through `start_acquisition()` share the active policy cap. `low_energy_maintenance_v1` sets it to **2 true-new words/day** (legacy rollback: 30). `source` remains curriculum provenance, while `acquisition_episode_kind` records `new` versus `leech_reintro`; only true-new episodes consume the cap. Recovery still activates at 5 actionable/protected Box-1 words, 30 due Box-2 words, **or 750 strict main-lane FSRS words due**. The earned budget uses one primary reading `ReviewLog` per answered card: 0 below 40 cards or below 80% primary accuracy, 1 after 40+ cards at acceptable accuracy, and 2 after 100+ cards at ≥85%. Collateral rows and passage child logs cannot manufacture permission. The rollback values remain 0/8/30. **v1.1 (2026-09-17):** the Box-1 trigger no longer counts a due word left unserved through seven learner-active days, and leech reintroduction stops one Box-1 place below the trigger (see Leech Management). Full protocol and stop rules: `research/low-energy-maintenance-experiment-2026-09-03.md`.
- **Pipeline backlog gate**: Reserved intro slots suppressed when acquiring pipeline exceeds a dynamic threshold keyed on recent word-level ReviewLog accuracy (last 2 days, min 10 reviews). Current values in `sentence_selector.py`: `PIPELINE_BACKLOG_THRESHOLD = 80` (accuracy < 80%), `MID_ACCURACY_INTRO_BACKLOG_CAP = 120` (80–90%), `HIGH_ACCURACY_INTRO_BACKLOG_CAP = 200` (≥ 90%). The 40/60/120 earlier values were tightened upward during the aggressive intro trial. Undersized-session fill still works (when due < limit). Resumes automatically when pipeline drains below threshold.
- **Low-tier intro gate**: When box-1 acquiring count exceeds `LOW_TIER_BLOCK_BACKLOG` (60), candidates whose source is in `LOW_TIER_INTRO_SOURCES` (`wiktionary`, `story_import`, `manual`, `flag_autocreate`, unsourced) are filtered out of the auto-intro candidate list, even during undersized-session fill. Active book/story words and high-tier sources (`textbook_scan`, `duolingo`, `avp_a1`) are unaffected. Forces the learner to clear actively-encountered backlog before introducing words from passive frequency lists.
- Recent accuracy ≥ `AUTO_INTRO_ACCURACY_FLOOR` (70%) over last 10+ reviews
- Per-call cap: `MAX_AUTO_INTRO_PER_SESSION` (5)
- Also fires when session is undersized (due words < limit) — backward-compatible path
- Selects highest-frequency encountered words
- **Never picks `proper_name` or `onomatopoeia` words** — these must be introduced manually via Learn mode

### 3.3 OCR / Textbook Scan

**Path**: `POST /api/ocr/scan-pages` → Gemini Vision extraction
**Initial state**: `acquiring`, Box 1, due immediately (learner pick, since
2026-11-15; see "Learner picks v1"). Legacy `preserve_known` / `start_acquiring`
params are accepted for old clients but ignored for learning state.
**Source**: `"textbook_scan"`
**Code**: `ocr_service.py`
**Intro-card rule**: OCR `total_encounters` is treated as import occurrence count, not learner familiarity, so repeated textbook-scan words can still get first-time intro cards when they enter acquisition.

Textbook scan is a learner pick, not proof of knowledge. Every scanned word that
has no review history (`new`/`encountered`, not a proper name, onomatopoeia or
function word) enters acquisition through `start_acquisition(source="textbook_scan")`,
which skips the daily/recovery budget for learner picks. Words with review history
(known/learning/lapsed/suspended) keep their state and card; a scan only increments
`total_encounters`.
Variant words detected post-import are redirected to their canonical lemma;
variant-scoped ULKs are reset to encountered.

### 3.4 Story Import

**Path**: `POST /api/stories/import` → morphological analysis + LLM translation
**Initial state**: New lemma created with `source="story_import"`, no ULK
**On story completion**: `encountered` ULK created
**Code**: `story_service.py:import_story()`, `complete_story()`

Unknown words in ordinary active stories get the weak +10.0 bonus in the word
selector. An active imported story gets the strong +195 target-text tier only
when `Story.metadata_json.curriculum_role == "primary"`; active/reader-visible is
not itself a curriculum decision. Proper nouns are detected and marked with `name_type` instead of
creating learning entries. Function words (~80 particles/prepositions/pronouns
from `FUNCTION_WORD_GLOSSES`) are also excluded from story word counts and
book page introduction. Unmapped tokens use the surface spelling heuristic;
mapped tokens use the resolved lemma and nullable `function_word_override`.
An explicit False prevents content homographs such as أُمّ “mother” from being
collapsed into أم “or”; every scheduling/review consumer uses this same helper.

### 3.5 Book Import (Children's Books)

**Path**: `POST /api/books/import` → per-page OCR → per-page LLM cleanup/diacritics/segmentation → LLM translation → story + sentence creation
**Initial state**: New lemma created with `source="story_import"`, ULK created as "encountered" (source="book")
**Code**: `book_import_service.py`

Pipeline processes each page individually (not merged), preserving page boundaries:
1. Cover metadata extraction via Gemini Vision
2. Parallel per-page OCR → per-page `cleanup_and_segment()` (each sentence tagged with `page_number`)
3. LLM translation of all sentences
4. Story creation (reuses `story_service` helpers) with StoryWords tagged by page
5. Sentence + SentenceWord creation with `source="book"`, `page_number` set
6. "Encountered" ULK records created for all book lemmas without existing ULK
7. Safety net: cron Step G ensures no book words are missing ULK records

**Page-level readiness**: API returns `page_readiness` array with per-page `new_words`, `learned_words`, and `unlocked` status. A page is unlocked when all its content words are at least acquiring.

**Page-based word priority**: Active book words get a strict page-order priority in `word_selector.py`: bonus = `200.0 - page * 2.0`. Page 1 words rank before page 2 within the book path. Top-ranked frequency-core words can now outrank book words when the system is closing general-reading gaps.

**Book sentence lifecycle** (added 2026-04-16): Book sentences have a different lifecycle from LLM sentences — they're real passages, not disposable scaffolding:
1. **Import**: sentences created with `is_active=True`, `source="book"`, `page_number` set
2. **Cap pressure**: if the pipeline is full, unshown book sentences may be deactivated by cap enforcement. However, unshown (`times_shown=0`) book sentences are **protected** from both cap-enforcement (Step 0) and rotation (`rotate_stale_sentences.py`).
3. **Page goes green**: cron Step G1b (`step_reactivate_book_sentences`) checks every 3h which book pages are fully comprehensible (all non-function-word lemmas are known/learning/acquiring/lapsed). Inactive sentences on green pages are reactivated.
4. **Shown once**: sentence enters review pool, learner reads the real passage. Book sentences get 1.3x scoring preference in session builder.
5. **Normal retirement**: after being shown at least once, book sentences are subject to normal retirement rules (stale rotation, cap enforcement). They've served their purpose.

**Sentence tracking**: `sentences_seen` / `sentence_count` returned in API for book stories.

**Image persistence**: Uploaded images saved to `data/book-uploads/<timestamp>/` for retry on failure.

#### Bilingual book reader passage evidence (2026-08-03)

The dedicated reader is deliberately separate from sentence review. Importing,
opening, translating, tapping, moving backward, and abandoning a draft create no
learner evidence. `POST /api/stories/{story_id}/pages/{page}/complete` accepts the
exact stored positions from one or two consecutive server-built reader passages and
rejects evidence outside that range. Normal sentences stay whole; consecutive
headings travel together, while unusually long literary comma-chains split only
at preserved punctuation into roughly 24–48-token book passages.

- **Untapped canonical lemma:** create/raise an ordinary `acquiring` row to a
  Box-2 floor, due after the normal Box-2 interval. Never downgrade Box 2/3,
  FSRS, or suspended state; never write a synthetic rating-3 ReviewLog.
- **Tapped existing lemma:** there is no `Don't learn` branch. A row with no
  learner state is started in acquisition and receives rating 1; an acquiring
  row uses `submit_acquisition_review(1)`; every other established row uses
  `submit_review(1)`. Thus an acquisition Box-3 or FSRS miss is byte-for-byte the
  normal review transition and history event.
- **Tapped genuinely new surface:** normal exact/clitic/canonical resolution and
  the shared `run_quality_gates(..., background_enrich=False)` pipeline run first.
  A still-new canonical enters Box 1 due immediately, without a fabricated prior
  failure. If dedup resolves it to an existing canonical, the existing-word miss
  rule applies.
- **`Don't learn`:** valid only for a server-confirmed unmapped token. The token is
  excluded before translation, lemma creation, enrichment, and learner writes.
  An existing lemma ID is rejected even if the UI is stale.
- **Guided policy:** a token with no learner row or only `new`/`encountered`
  state is inert by default. Content vocabulary exposes its short gloss inline;
  function words and proper names stay visually clean but are still inert until
  explicitly missed. `learn_token_positions` may name only server-confirmed
  inline-gloss positions and starts their canonical at Box 1 due immediately,
  after full enrichment when needed, with no ReviewLog because the answer was
  visible. Already introduced tokens retain the normal miss/untapped semantics.

Passage receipts live in `Story.metadata_json.book_reader.passages`, keyed by page
and exact token range. The stable client review ID makes a lost-response replay
a no-op; a revisit may submit a fresh receipt only to add newly discovered misses.
Receipts retain guided inert positions: switching that passage to clean mode, or
explicitly learning a guided word later, activates only the previously excluded
canonical cohort rather than replaying established-word evidence.
The receipt also advances `book_reader.location` for exact server-side resume.
Slow enrichment commits/releases its own work before the short learner-state
transaction, preserving the SQLite no-write-lock-during-LLM invariant.

**Gate audit:** no new knowledge state exists. Box-2 reader rows are standard
`acquiring` rows already understood by comprehensibility, book/corpus acquiring,
unknown-scaffold, backlog, cohort, intro-card, and listening gates. Canonical
resolution precedes the one-outcome-per-lemma loop. Untouched suspended rows stay
suspended; an explicit tap is authoritative review evidence.
Guided mode introduces no additional state: inert words have no mutation, and an
opt-in uses the existing Box-1 acquisition shape. Its bypass of the clean Box-2
floor is explicit, server-validated, and logged by `reader_policy="guided"`.

### 3.6 Duolingo Import

**Path**: `python3 scripts/import_duolingo.py`
**Initial state**: Depends on import configuration. Originally created FSRS cards;
now should create `encountered` ULK.
**Source**: `"duolingo"`

### 3.7 Story Completion (Collateral Credit)

**Path**: User completes a story → `POST /api/stories/{id}/complete`
**Effect on unknown words**: Creates `encountered` ULK (no FSRS card)
**Effect on known words**: Real FSRS review submitted (rating=3)
**Code**: `story_service.py:complete_story()`

### 3.8 Sentence Review (Collateral Credit)

**Path**: Any non-function word appears in a reviewed sentence
**Effect**: Word auto-introduced into acquisition (Leitner box 1, `due_immediately=False`)
via `start_acquisition(source="collateral")`, then gets its first acquisition review
**Code**: `sentence_review_service.py` → `acquisition_service.py:start_acquisition()`

**Foundational principle**: Every word in every sentence remains visible to the
learning engine and produces encounter/token evidence. Scheduling credit applies to:
- **Words with no ULK**: auto-introduced + first review submitted
- **Encountered words**: auto-introduced + first review submitted (with the
  distributed-day policy, first correct → Box 2 and next-day confirmation)
- **Acquiring words**: routed through `submit_acquisition_review()` (advances boxes, graduation tiers fire)
- **Learning/lapsed words and due/failed/primary known words**: routed through FSRS `submit_review()`

`low_energy_maintenance_v1` adds one narrow evidence classification after
canonical resolution. A clean reading-mode collateral appearance of a `known`,
not-due FSRS word at current retrievability ≥0.97 is stored as exposure-only:
`total_encounters`, variant stats, and protocol-v3 token evidence still advance,
but FSRS, `times_seen`, and `times_correct` do not. Primary words, anything due,
ratings 1/2, acquiring/learning/lapsed words, listening, and lower/unknown R retain
normal credit. This prevents incidental easy context from indefinitely replacing
a real scheduled validation.

The true-new chokepoint remains the only throttle on encountered collateral:
2/day during the experiment, 30/day under the legacy rollback. A dense card is
prevented at selection time instead of silently dropping evidence at review time.

### 3.9 Quran Verse Review (Lemma Promotion)

**Path**: User reviews a verse → `POST /api/review/verse` → `_maybe_promote_quran_lemmas()`
**Effect**: Quran-only `encountered` lemmas promote to `acquiring` (Leitner box 1) when they
appear in ≥3 distinct verses with `srs_level >= 2` (rated "got_it" at least once).
**Source**: `"quran"`
**Code**: `quran_service.py:_maybe_promote_quran_lemmas()`

Only lemmas with `gates_completed_at IS NOT NULL` are promoted (quality gate must have
completed during Quran lemmatization). Runs after every verse review — scans only the
lemmas in the just-reviewed verse, then checks their cross-verse appearance count.

**Constant**: `QURAN_PROMOTION_THRESHOLD = 3` in `quran_service.py`.

---

## 4. Phase 1: Encountered

```
┌─────────────────────────────────────────────────────────────────┐
│ ENCOUNTERED                                                      │
│                                                                  │
│ • ULK exists with knowledge_state="encountered"                  │
│ • No FSRS card (fsrs_card_json = NULL)                          │
│ • No acquisition box                                             │
│ • total_encounters may be incremented                            │
│ • Contributes to story readiness calculations                    │
│ • Does NOT count as known for comprehensibility gate             │
│ • Appears in Learn mode candidates with encountered_bonus=0.5    │
│ • Appears in auto-intro pool (highest frequency first)           │
│                                                                  │
│ EXIT: (1) Collateral appearance in reviewed sentence → auto-     │
│       introduce + review → Tier 0 graduation if understood       │
│       (2) Learn mode introduce                                   │
│       (3) Auto-intro during session building                     │
└─────────────────────────────────────────────────────────────────┘
```

**Key change (2026-03-18)**: Encountered words are no longer a dead zone. When an
encountered word appears as scaffold in a reviewed sentence, it is auto-introduced
to acquisition and immediately reviewed. Familiar words understood on first review
move to Box 2 and confirm on a second UTC day before FSRS. This is the primary flow for encountered words
to enter the system — collateral exposure in sentences, not explicit auto-introduction.

**Intro cards**: All acquiring words with `times_seen == 0`, `experiment_intro_shown_at IS NULL`,
and fewer than 5 prior encounters get intro cards, regardless of whether they were introduced
explicitly or collaterally. Intro cards are interleaved with review sentences in the session
(not front-loaded) — pattern: 2 intro cards first, then 1 every 3 sentences. Sentences sharing
words with a recently-shown intro card are spaced apart for better retention. A new lemma whose
root siblings (incl. its own masdar) are already known still gets a full intro card by design — it
is a "warm" word, not a duplicate; see `design-principles.md` §Lemma Identity / §Intro Cards.

**Comprehensibility gate**: Encountered words still do **not** count as known for the
gate. This means sentences won't have many encountered scaffold words, which naturally
limits how fast the encountered pool drains. Future tuning: count high-encounter words
(≥8) as known for the gate to allow harder sentences.

---

## 5. Phase 2: Acquiring (Leitner 3-Box)

**Code**: `backend/app/services/acquisition_service.py`

### Box System

```
           ┌─── Correct (rating≥3) ───┐
           │                           │
     ┌─────▼─────┐              ┌─────▼─────┐              ┌──────▼─────┐
     │  BOX 1    │  Correct     │  BOX 2    │  Correct     │  BOX 3    │
     │  4 hours  │─────────────>│  1 day    │─────────────>│  3 days   │
     │ (encoding)│  (always OK) │(consolid.)│(only if due) │(retention)│
     └─────▲─────┘              └─────┬─────┘              └─────┬─────┘
           │                          │                          │
           │      Fail (rating=1)     │      Fail (rating=1)     │
           └──────────────────────────┘──────────────────────────┘
                      Reset to Box 1

     Box advancement rules (2026-05-17):
       Box 1→2: allowed within-session except inside the intro-card
                working-memory gap
       Box 2→3: ONLY when acquisition_next_due <= now (enforce inter-session spacing)
       Graduation: Tiered — with distributed-day policy, early fast-track
                   requires a successful confirmation on a second UTC day

     Within-session reviews of not-yet-due words:
       - Still count for times_seen / times_correct (exposure credit)
       - Do NOT advance the box or reset the timer

     Hard (rating=2): Stay in current box, reschedule if due
       - Exception: protocol-v3 yellow + `mixed_up` keeps stored rating 2 but
         applies effective acquisition rating 1 and resets to Box 1
     Fail (rating=1): ALWAYS reset to box 1 (regardless of due status)
     Exception: words with 0% accuracy use shorter retries:
       - Rating 2 + never correct: retry in 10 minutes
       - Rating 1 + never correct: retry in 5 minutes
       Normal intervals resume after first correct answer.
```

### Constants

```python
BOX_INTERVALS = {1: 4h, 2: 1d, 3: 3d}
GRADUATION_MIN_REVIEWS = 5
GRADUATION_MIN_ACCURACY = 0.60
GRADUATION_MIN_CALENDAR_DAYS = 2
FAST_GRAD_INTRO_GAP = 10m
FAST_INTRO_RETRY_INTERVAL = 30m
ELAPSED_GRADUATION_MIN_INTERVAL = 3d   # Tier E: correct review after this real gap → graduate
ACQUISITION_GRADUATION_POLICY_VERSION = 2
DISTRIBUTED_DAY_GRADUATION_POLICY_VERSION = 1
```

### Graduation Criteria (Tiered — 2026-03-03)

Graduation uses a tiered system. Tier 0/1/2 can fire on **any successful
review** (including collateral appearances in sentences targeting other
words). Tier 3 requires the word to be due
(`acquisition_next_due <= now`). All tiers require the graduating review to
have `rating >= 3`.

**Why collateral reviews count for graduation (tiers 0-2)**: Collateral
recognition is real evidence and does not need a primary/due label. With the
distributed-day policy, the evidence may come from collateral reviews but must
span a second UTC day before early graduation.

**Tier 0 — First correct**: With the distributed-day flag off, the historical
instant-graduation behavior remains. With it on, a first correct advances to
Box 2 due the next day rather than graduating.

**Distributed confirmation (2026-07-31)**: A later successful acquisition
review on another UTC day graduates immediately when the word has at least two
correct acquisition reviews and at least 80% cumulative accuracy. This adds one
spaced confirmation without forcing an otherwise redundant complete box cycle.

**Tier E — Elapsed-interval graduation (2026-07-08)**: If a correct review (rating ≥ 3, not inside the intro working-memory window) lands after at least `ELAPSED_GRADUATION_MIN_INTERVAL` (= 3 days) of real elapsed time since the *previous* review, the word graduates from **any box**. Rationale: surviving a long interval is exactly the consolidation proof the Leitner ramp exists to establish — 3 days already exceeds Box 3's interval and a fresh graduate's initial FSRS stability (S₀(Good) ≈ 2.3 d). The fixed box intervals otherwise discard this signal, so a word recognized 14 days overdue used to merely advance one box (the inverse of how the FSRS phase rewards long successful intervals). A *failed* review after a long gap means the word was forgotten, so it resets to Box 1 rather than graduating. Elapsed is measured as `now − last_reviewed` (the retention interval just demonstrated), captured before the review updates `last_reviewed`. This is the primary reason words graduate cleanly when a learner returns from a break with a pile of overdue acquiring words.

**Intro working-memory gate** (expanded 2026-05-17): if the intro card was shown within `FAST_GRAD_INTRO_GAP = 10 minutes`, a correct review is counted as a real exposure but must not prove consolidation. During that window, Tier 0 is skipped, Box 1 stays Box 1, Tier 1/2 graduation is blocked, and the word is scheduled with `FAST_INTRO_RETRY_INTERVAL = 30 minutes`. Production data on 2026-05-17 showed most current Box 2 words had their first correct review within two minutes of the intro card; those were working-memory recognitions, not durable next-day readiness. Words with no intro card shown (e.g. encountered → auto-introduced via collateral) bypass the gate and can still fast-grad.

**Tier 1 — Perfect accuracy**: current rating ≥3, 100% cumulative accuracy,
and 3+ reviews → graduate from any box, subject to the distributed-day guard
when enabled.

**Tier 2 — High accuracy**: current rating ≥3, ≥80% cumulative accuracy, 4+
reviews, and box ≥2 → graduate, subject to the distributed-day guard when
enabled.

**Tier 3 — Standard** (original criteria, **requires is_due**):
1. `acquisition_box >= 3`
2. `times_seen >= 5`
3. Cumulative accuracy (`times_correct / times_seen`) >= 60%
4. Reviews span at least 2 distinct UTC calendar days (sleep consolidation)

**Success gate (2026-07-25)**: Graduation never fires on rating 1 or 2.
Production history contained 2/2,106 graduations on rating 2 because cumulative
accuracy still met Tier 3; one exact regression fixture now protects the gate.
The review remains valid negative/Hard evidence and the word waits for a later
successful retrieval. See
`research/acquisition-graduation-success-gate-validation-2026-07-25.md`.

Every new acquisition log stamps
`graduation_policy_version = 2`, `distributed_day_policy_version`,
`distributed_days_confirmed`, `early_graduation_blocked`, `is_due_at_review`,
`elapsed_since_last_seconds`, and pre/post counters. These are prospective
analysis boundaries; historical rows are not backfilled.

### Why Two Phases (Encoding vs Consolidation)

Box 1 is the "encoding" phase — initial exposure and within-session repetition. Research
shows that massed practice (multiple exposures in a short window) is effective for initial
encoding. Box 1→2 advancement is therefore allowed within-session only after the
intro-card working-memory gap has passed. Immediate correct answers still count toward
`times_seen` / `times_correct`, but they stay in Box 1 so the learner gets another
sentence soon instead of a premature next-day Box 2 card.

Boxes 2-3 are the "consolidation" phase — inter-session spacing with sleep cycles. The
1-day and 3-day intervals enforce real memory consolidation. These must be due before
advancement. This two-phase approach was added 2026-02-14 after data showed words
graduating in 9 minutes via within-session box jumping (10.5% immediate lapse rate).

### On Graduation

```python
def _graduate(ulk, now):
    ulk.knowledge_state = "learning"
    ulk.acquisition_box = None
    ulk.acquisition_next_due = None
    ulk.graduated_at = now
    # Create initial FSRS card with the shared production scheduler.
    # Use Easy when 2+ known root siblings provide a familiarity boost.
    card = Card()
    rating = Rating.Easy if known_root_siblings >= 2 else Rating.Good
    new_card, _ = fsrs_scheduler.review_card(card, rating, now)
    ulk.fsrs_card_json = new_card.to_dict()
```

The initial FSRS stability after ordinary graduation is S₀(Good) ≈ 2.3 days,
with the standard 10-minute learning step first. Root-boost Easy graduation
skips into Review with S₀(Easy) ≈ 8.3 days and uses the same retention target as
later reviews: about 8 days under low-energy maintenance v1.1 (90%), about 3
days under the legacy 95% rollback. Before 2026-07-27 that path accidentally used
a local 90% scheduler regardless of the production target. For standard graduates, the word
has been seen 5+ times with 60%+ accuracy over 4+ days — a genuine learning
signal.

### Within-Session Repetition

Acquiring words get repetition within each session, with a per-box target:
`BOX1_MIN_EXPOSURES` = 2 and `BOX2_MIN_EXPOSURES` = 2. Box-2 was lowered from
4 → 2 on 2026-05-04; box-1 followed on 2026-07-27 after bounded production
snapshot replay showed identical base due-word coverage with typically 3–5
fewer cards per 10-card request. This is a target for planned repetitions, not
a failure cap: rating-1 failures remain in the separate uncapped retry queue.

Additionally, the **frontend auto-skips mature duplicate sentence cards** only
when the primary lemma and every explicit due lemma on that card already have a
successful current-session outcome. Variant/surface outcomes are reconciled to
the canonical scheduling lemma and any failure remains sticky. Missing due metadata
fails closed (legacy cards infer from word-level `is_due`), and a due acquiring
word vetoes the skip even after success so all planned Box-1/2 encoding repetitions
remain visible. The auto-skip is implemented as a single-pass forward scan in
`frontend/app/index.tsx` (jumps directly to the first non-skippable slot, no
per-card flicker). If the scan reaches the end of the session, results.total
is bumped to `totalCards` so the session-complete screen fires (without this
bookkeeping the last card would re-render with the answer hidden — see
2026-05-06 entry in the experiment log).

The session builder uses a multi-pass expanding interval approach:

```
Session with 3 acquiring words (A, B, C):

  [1] Easy review (warm-up)
  [2] Sentence with word A          ← 1st exposure
  [3] Sentence with word B          ← 1st exposure
  [4] Due review (FSRS word)
  [5] Sentence with word A          ← 2nd exposure (gap=2)
  [6] Sentence with word C          ← 1st exposure
  [7] Due review (FSRS word)
  [8] Sentence with word B          ← 2nd exposure (gap=4)
  [9] Sentence with word C          ← 2nd exposure (gap=2)
  [10] Easy review (positive end)
  ... up to 15 extra slots for additional exposures
```

**Code**: `sentence_selector.py` lines 673-707, after greedy set cover.

---

## 6. Phase 3: FSRS-6 (Long-Term Retention)

**Code**: `backend/app/services/fsrs_service.py`
**Library**: py-fsrs ≥ 6.0.0 (FSRS-6 algorithm with same-day review support via w17-w19)

### How FSRS Works

FSRS (Free Spaced Repetition Scheduler) models memory as a function of two variables:
- **Stability (S)**: How many days until there's a 90% chance of forgetting.
  Higher = more durable memory.
- **Difficulty (D)**: How inherently hard the card is. Range 0-10.

After each review, FSRS updates both values based on the rating:

| Rating | Name | Meaning | Effect on S | Effect on D |
|--------|------|---------|-------------|-------------|
| 1 | Again | Complete failure | Reset to ~S₀ | Increase |
| 2 | Hard | Recalled with difficulty | Modest increase | Slight increase |
| 3 | Good | Normal recall | Standard increase | No change |
| 4 | Easy | Effortless recall | Large increase | Decrease |

The table describes FSRS's internal ratings. Alif's UI rating 2 has a stricter
meaning: the learner did **not** retrieve the word before revealing the answer,
but recognized it afterward. From scheduler-policy v2 onward, a mature FSRS
rating 2 is therefore stored unchanged as `ReviewLog.rating=2` but applied to
FSRS as `Again` with desired retention 0.90 and `relearning_steps=()`. This
creates a short follow-up interval without duplicating the separate same-session
checkpoint experiment. Rating 1 keeps the standard FSRS relearning policy and
the frontend's uncapped retry-all behavior. Acquisition continues to interpret
rating 2 inside the box system: stay in the current box and do not graduate.

### Initial Stability Values (FSRS-6 Defaults)

```
S₀(Again) = 0.212 days (~5 hours)
S₀(Hard)  = 1.293 days
S₀(Good)  = 2.307 days
S₀(Easy)  = 8.296 days
```

### State Mapping

```python
FSRS State.Learning   → knowledge_state = "learning"
FSRS State.Review     → knowledge_state = "known"
FSRS State.Relearning → knowledge_state = "lapsed"
```

**Stability floor**: If FSRS reports `State.Review` (known) but stability < 1.0 day,
the code overrides to `"lapsed"`. This catches cases where FSRS says a word is in the
review state but the memory is actually fragile.

### Review Submission Flow

```
submit_review(lemma_id, rating_int)
    │
    ├── Fetch or create ULK
    ├── Parse existing FSRS card (or create new)
    ├── Snapshot pre-review state (for undo)
    │
    ├── scheduler.review_card(card, rating, now)
    │   └── Returns (new_card, review_log)
    │
    ├── Apply stability floor: known + S<1.0 → lapsed
    │
    ├── Update ULK:
    │   ├── fsrs_card_json = new_card.to_dict()
    │   ├── knowledge_state = mapped state
    │   ├── times_seen += 1
    │   └── times_correct += 1 (if rating ≥ 3)
    │
    └── Create ReviewLog with pre-review snapshot
```

---

## 7. Focus Cohort — Controlling Review Bandwidth

**Code**: `backend/app/services/cohort_service.py`

### Problem It Solves

Without a cohort system, 500+ words compete for ~100 reviews/day. Each word gets
reviewed roughly once per 5-6 days. Research shows this is insufficient — words need
2-3 reviews/day during the consolidation window.

### How It Works

```
MAX_COHORT_SIZE = 2000  # raised from 200 on 2026-04-11

┌────────────────────────────────────────────┐
│           FOCUS COHORT (≤2000)             │
│                                            │
│  ┌──────────────────────────────────────┐  │
│  │ ALL acquiring words (always included)│  │
│  │ (Leitner boxes 1-3)                 │  │
│  └──────────────────────────────────────┘  │
│                                            │
│  ┌──────────────────────────────────────┐  │
│  │ Remaining slots filled by FSRS      │  │
│  │ due words, sorted by LOWEST         │  │
│  │ stability first (most fragile)      │  │
│  └──────────────────────────────────────┘  │
│                                            │
└────────────────────────────────────────────┘

         Words outside cohort:
         NOT reviewed this session
         (even if technically "due")
```

### Algorithm

1. Query all non-suspended, non-encountered ULK records
2. All `acquiring` words go into the cohort unconditionally
3. All FSRS words where `due_date <= now` become candidates
4. Sort FSRS candidates by stability ascending (lowest = most fragile)
5. Fill remaining slots (`MAX_COHORT_SIZE - acquiring_count`) from sorted list
6. Return the set of lemma_ids

**Effect**: During session building, `build_session()` filters due_lemma_ids through
the cohort. Words due but outside the cohort are ignored for this session.

---

## 8. Session Building — The Core Algorithm

**Code**: `backend/app/services/sentence_selector.py:build_session()`
**Endpoint**: `GET /api/review/next-sentences?limit=10&mode=reading`

This is the most complex piece of the system. It assembles a session of sentence-based
review cards, optimizing for due-word coverage, comprehensibility, and difficulty
progression.

### Complete Pipeline

```
build_session(db, limit=10, mode="reading")
    │
    ▼
┌─────────────────────────────────────────────┐
│ STAGE 1: Classify All Words                  │
│                                              │
│ Load all non-suspended ULK records           │
│ Skip function words (never scheduled)        │
│ For each word, determine:                    │
│   • Is it acquiring? Check acquisition_due   │
│   • Is it FSRS due? Check card.due           │
│   • Map stability (pseudo for acquiring:     │
│     box1→0.1, box2→0.5, box3→2.0)           │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 2: Focus Cohort Filter                 │
│                                              │
│ due_lemma_ids ∩ cohort_ids                   │
│ Words due but outside cohort → ignored       │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 3: Auto-Introduce (if session needs)   │
│                                              │
│ slots_needed = limit - len(due_lemma_ids)    │
│ Guards:                                      │
│   1. slots_needed > 0 (session undersized)   │
│   2. recent accuracy ≥ 70%                   │
│ Slots = min(accuracy_band, slots_needed, 10) │
│ No global cap on acquiring count —           │
│ session limit is the natural throttle.       │
│ Select top frequency encountered words       │
│ start_acquisition(due_immediately=True)      │
│ Add to due_lemma_ids                         │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 4: Fetch Candidate Sentences           │
│                                              │
│ Find active sentences containing ≥1 due word │
│ Apply comprehension-aware recency filters:   │
│   • Never shown: always eligible             │
│   • understood: 7-day cooldown               │
│   • partial: 4-hour cooldown                 │
│   • no_idea: 30-min cooldown                 │
│   • shown, no comprehension: 1-day cooldown  │
│                                              │
│ Rescue pass: due words with zero fresh       │
│ sentences get stale ones (0.3× penalty)      │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 5: Score Each Candidate                │
│                                              │
│ For each sentence:                           │
│   1. Count due words covered                 │
│   2. Comprehensibility gate (≥70% known)     │
│   3. Difficulty match quality (DMQ)          │
│   4. Grammar fit (0.8-1.1)                   │
│   5. Diversity (1/(1+times_shown))           │
│   6. Scaffold freshness                      │
│   7. Rescue penalty (0.3 if stale rescue)    │
│                                              │
│   Score = covered^1.5 × DMQ × gfit          │
│           × diversity × freshness            │
│           × source_bonus × rescue_penalty    │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 6: Greedy Set Cover                    │
│                                              │
│ While due words remain AND under limit:      │
│   Pick sentence with highest score           │
│   Remove covered words from remaining set    │
│   Recalculate scores for remaining candidates│
│   Add to selected list                       │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 7: Acquisition Repetition              │
│                                              │
│ For each acquiring word in selected:         │
│   Per-box target: box-1 → 2 reps,            │
│   box-2 → 2 reps.                            │
│   Session can grow up to +15 extra slots.    │
│   Multi-pass: target_count 2 → ... → max.    │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 8: Ordering (Easy Bookends)            │
│                                              │
│ Easiest sentence (highest stability) → first │
│ 2nd easiest → last                           │
│ Hardest sentences → middle                   │
│ (Serial position effect: strong start/end)   │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 9: On-Demand Generation (if needed)    │
│                                              │
│ If uncovered due words remain:               │
│   Generate sentences via LLM (parallelized)  │
│   Using current vocabulary as scaffold       │
│   Store in DB for future reuse               │
│   Add to session items                       │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 10: Fill Phase (if undersized)         │
│                                              │
│ If len(items) < limit:                       │
│   Auto-introduce MORE words (same demand-    │
│   driven logic: slots = limit - items).      │
│   No global acquiring cap — session limit    │
│   is the natural throttle.                   │
│   Skip pre-generation (on-demand handles it) │
│   Generate on-demand sentences for fill words│
│   Ensures sessions stay full when the user   │
│   has reviewed everything due.               │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ STAGE 11: Build Response                     │
│                                              │
│ For each selected sentence:                  │
│   • primary_lemma_id (target or first due)   │
│   • word_dicts with gloss, stability, root   │
│   • grammar features                         │
│   • audio_url                                │
│   • is_intro flag for auto-introduced words  │
│   • selection_info: reason, score, order,    │
│     word_reason, score component breakdown   │
│                                              │
│ Also: reintro_cards for struggling words       │
│   (struggling words also get sentences via     │
│    normal greedy + acquisition repetition)      │
│ Also: experiment_intro_cards for A/B test    │
│ Also: intro_candidates for Learn mode        │
└─────────────────────────────────────────────┘
```

### Sentence Pre-Warming

The frontend warms material and caches speculative fallback sessions:

1. **Near end of session (3 cards left)**: download one speculative next queue, and
   `POST /api/review/warm-sentences` (returns 202)
   pre-generates sentences in the background using multi-target generation for focus cohort
   gaps and likely auto-introduction candidates with < 2 active sentences.

2. **Speculative cache**: `GET /api/review/next-sentences?prefetch=true` may select due or
   almost-due material but passes `allow_intro_mutations=False`: it cannot auto-introduce,
   promote a cold sentence word, create an acquisition episode, or consume the intro budget.
   Before returning, it omits any whole card containing a cold word that the live path would
   have promoted and taught first, then recomputes actual due coverage and intro cards.
   The session-complete request is deferred 3s so it does not compete with `session-end`.
   Background prefetch stages future queues. **Next Session** consumes downloaded content
   immediately, after disposing of the completed/abandoned tail. Only a cache-empty load or
   explicit fresh-session action performs a non-prefetch build and stateful introduction.
   Repeated downloaded maintenance sessions can therefore defer new intake; preloading must
   never bypass the cold-word/intro-budget safety gates to compensate.

3. **Background warm after session load**: Every non-prefetch session load triggers
   `warm_sentence_cache()` as a FastAPI background task. It generates new sentences
   for gap words so the next session has more pre-built material. It does **not**
   rotate stale sentences; lifecycle rotation belongs to the locked cron/backfill
   path in `update_material.py`. If the material-update lock is already held,
   warm cache skips with `reason="material_update_active"` instead of competing
   with the cron/backfill. Acquiring words below 3 reviewable sentences now
   get a first-priority rescue lane before focus-cohort and
   speculative intro gaps; coverage is counted through `SentenceWord`, so
   collateral and multi-target sentences count. This rescue lane overrides
   generation backoff for acquiring words because they are already in active
   study; ordinary non-rescue backoff still applies. If a multi-target group
   fails to write coverage for a rescue word, warm cache falls back to
   single-target generation for that word. (Added: 2026-02-18; lock
   coordination: 2026-05-07; acquiring rescue: 2026-05-08)

**Fast session loads**: Non-prefetch session requests skip on-demand LLM generation
(`skip_on_demand=True`) for fast response (~1s instead of ~18s). This flag skips LLM
sentence generation but the **fill phase still runs** using pre-generated sentences from
the pool (DB queries only, no LLM). When a session is undersized, the fill phase
introduces new words via `_auto_introduce_words()` then finds existing active sentences
for them via `_find_pregenerated_sentences_for_words()`. Prefetch requests still do full
LLM generation since they already run in the background.
(Fix: 2026-02-18, perf: 2026-02-22, fill-phase-always: 2026-02-23)

**Bounded background work (2026-10-12)**: ordinary preload jobs select one queue at a time,
share a per-mode in-flight promise, and use a 12-second request timeout. Successful jobs
are throttled for five minutes on startup/resume/reconnect; near-end and completion may
force refresh, but still share an in-flight job. Failed/empty jobs are retryable on the next
trigger. Explicit flight downloads keep their multi-queue behavior. Lookup downloads run
separately and never delay making the queue available.

**Resume and freshness (2026-10-12)**: an unfinished active queue is a durable per-mode
pointer into the session cache, protected from eviction. Startup serves its unreviewed tail
regardless of age or remaining count, retaining its session ID. Otherwise it prefers the
newest downloaded queue younger than 30 minutes, then stale downloaded content, then a
fresh non-prefetch build if no content remains. The 30-minute TTL is a preference, not a
loading barrier or cache deletion rule. Background work prepares future queues; it never
swaps an in-progress queue or resets its results. Grammar requests populate a local cache
for a later queue instead of delaying or interrupting the current sentence.

The prior 15-minute in-session swap was also incorrectly gated on `results === null`,
which becomes false after the first submitted review. It has been removed. Earlier
observational associations between long gaps and comprehension do not demonstrate that
replacing a queue improves recall. Reviews still use current server learning state at
submission; delivery freshness does not change FSRS/acquisition algorithms or credit rules.
Cold-start restoration returns to the first unsubmitted sentence on its front side; unsent
word markings, undo history, and in-memory checkpoint/wrap-up state are not restored.
A device with no downloaded content still needs a successful network selection; the app
cannot promise first-ever/offline content it has never received.

### Scoring Deep Dive

#### Comprehensibility Gate

For each sentence, count **scaffold words** (non-due, non-function content words) and
check how many are in a "known" state:

```
scaffold = [w for w in content_words if not w.is_due and not w.is_function_word]
known = count where:
  - state in (known, learning, lapsed, acquiring)
comprehensibility = known / len(scaffold)
if comprehensibility < 0.60: SKIP this sentence
```

Words with `lemma_id=None` (unmapped) are included in the scaffold as unknown — they
count against the threshold rather than being silently excluded.

Key design choices:
- **Scaffold-only**: Due words (being reviewed this session) are excluded from the check —
  they're expected to be challenging.
- **All acquiring words count as known**: Words in the Leitner pipeline (any box) are
  actively being studied and the user has engaged with them in context. Previous box≥2
  gate caused session starvation after collateral credit introductions (2026-03-19).
- **Encountered does NOT count**: Passively imported words (OCR, book, story) that haven't
  been studied are treated as unknown. On-demand generation handles bootstrap.
- **60% threshold** (lowered from 70%) — the scaffold-only denominator is smaller, so 60%
  provides equivalent filtering without over-rejecting short sentences.

#### Difficulty Match Quality (DMQ)

Measures whether scaffold words (non-target words) are stable enough to support
comprehension of the weakest due word:

```
If weakest_stability < 0.5 days:
    Scaffolds need average stability ≥ 1 day → DMQ = 1.0
    Else → DMQ = 0.3 (heavy penalty)

If weakest_stability 0.5–3.0 days:
    Scaffolds need average > weakest → DMQ = 1.0
    Else → DMQ = 0.5

If weakest_stability > 3.0 days:
    DMQ = 1.0 (any scaffold is fine)
```

#### Scaffold Freshness

Penalizes sentences whose scaffold words have been over-reviewed (prevents the same
"easy" sentences from being reused forever):

```
For each scaffold word:
    freshness = min(1.0, FRESHNESS_BASELINE / times_seen)
    where FRESHNESS_BASELINE = 5

Overall = geometric_mean(per_word_freshness)
Floor at 0.1
```

#### Grammar Fit

```
For each grammar feature in the sentence:
    If never seen by learner: 0.8
    If low comfort: 1.0
    If moderate comfort: 1.0
    If high comfort: 1.1
Aggregate via mean → multiplier 0.8–1.1
```

#### Source Bonus (Book Sentences)

Sentences extracted from imported books get a 30% scoring preference over LLM-generated
sentences. When both a book sentence and an LLM sentence cover the same due word(s), the
book sentence is more likely to be selected:

```
source_bonus = 1.3 if sentence.source in {"book", "corpus"} else 1.0
```

This bonus is applied in both the initial candidate scoring and the set cover re-scoring.
The comprehensibility gate (≥60% known scaffold) still filters incomprehensible book sentences —
early on, most book sentences fail the gate (especially when most words are box-1 acquiring,
which don't count as known) and LLM sentences fill the gap. As the user reviews book vocabulary
and words advance to box 2+, book sentences gradually become comprehensible and replace
LLM-generated ones naturally.

#### Sentence Quality Multiplier

LLM-generated sentences carry persisted quality-review metadata once they have
passed or failed the Haiku naturalness/translation gate:

```
quality_multiplier = 0.0   if natural=false or translation_correct=false
quality_multiplier = 1.0   if natural=true and translation_correct=true
quality_multiplier = 0.55  for legacy LLM rows with no persisted review
quality_multiplier = 1.0   for legacy book/corpus rows with no completed review
```

The selector skips failed-quality LLM rows entirely, prefers approved LLM rows
over legacy unreviewed rows, and keeps unreviewed rows as fallback material when
they are the only available way to exercise due words. The multiplier is about
semantic plausibility and translation correctness, not sentence length: short
sentences remain valid when they make sense and cover due vocabulary naturally.

Imported authentic rows retain neutral scoring until they receive a persisted
review. After review, both `quality_natural` and
`quality_translation_correct` must be exactly true. A completed failure or
malformed NULL verdict scores zero and is also excluded by the central
reviewability SQL gate, so another maintenance path cannot make it visible by
flipping `is_active`.

#### Frequency Main Lane / Slow Lane (2026-05-04)

The aggressive 30/day experiment separates due words by curriculum importance before
set cover:

- **Main lane**: all acquiring words, all frequency-core/proxy rank <=5,000 due
  words, and due words whose learning/lexical source is not an artifact source.
- **Slow lane**: low/null-rank FSRS debt from artifact-heavy sources
  (`textbook_scan`, `book`, `story_import`, `scaffold`, `book_ocr`).
- **Sampling**: slow lane is capped at 10% of session budget, oldest-overdue
  first inside that budget.

**Book-frequency lanes (`book_frequency_v1`, 2026-11-25).** While
`book_frequency_entries` has rows and `ALIF_BOOK_FREQUENCY_LANES` is not `0`, the rule above
is replaced: main lane = acquiring words, book rank <= `BOOK_MAIN_LANE_MAX_RANK` (2,000),
ULK source `snap`/`preread`, or an attention reason ending in `reading_target`,
`reading_recurrence` or `learner_pick`; every other due word is slow lane.
`effective_frequency_ranks()` returns the book rank (absent words: 20,001). The same switch
makes `modern_frequency_ranks()` the book rank, so `automatic_attention_v2` uses book rank
<= 2,000 as "broad frequency", drops the Hindawi and unknown-rank protections, and stages
top-band words that have no learner row (source `book_frequency`). Intake tiers under the
switch: book rank <= 500 / 1,000 / 2,000 = 340 / 335 / 330, above learner pick (320) and
reading target (300+). Leech reintroduction order uses the book rank. The fused core rank is
not used for any of these while the switch is on, because it ranks in-vocabulary lemmas
first. Gate audit: the recovery trigger counts main-lane FSRS due only, so it falls with the
lane; the missed-word and acquiring reserves bypass the frequency lane as before.

This does not delete old book/OCR debt. It prevents low-frequency artifact debt
from crowding out high-frequency general-reading progress while still making the
debt visible in the daily goal.

#### Within-Session Scaffold Diversity

During greedy set cover, tracks which scaffold words have already been selected. Applies
exponential decay to penalize reuse:

```
session_diversity = SESSION_SCAFFOLD_DECAY ^ max_prior_appearances
where SESSION_SCAFFOLD_DECAY = 0.5

1st use → 1.0x, 2nd → 0.5x, 3rd → 0.25x, 4th → 0.125x
```

This prevents the same high-frequency scaffold words (e.g., طالب, أستاذ, جميل) from
appearing in every sentence of a session. The decay is exponential but never reaches zero,
so a sentence covering many due words can still win over a more diverse single-word sentence.

For due-dense sentences, freshness and within-session scaffold diversity are relaxed
to a 0.8 floor only when the sentence covers at least two still-ready due words.
Single-target sentences still pay the normal freshness/diversity penalties.

#### Oldest-Overdue-First Block (2026-05-04)

Before normal greedy set cover, the selector reserves up to five early selections for
the oldest overdue due words. This shrinks aged debt without letting old single-word
cards dominate the entire session.

**Frequent-word intake (`frequent_word_intake_v1`, 2026-11-25; `frequent_intake.py`).**
Learner picks bypass the intake budgets and keep Box 1 loaded, which held the ordinary
true-new budget and leech reintroduction shut. Frequent words (book rank <= 2,000, or an open
reading target in `alkitaab_part1` / `madinah_book1`) therefore have their own allowance,
measured against their own Box-1 load:

| Constant | Value | Meaning |
|---|---|---|
| `FREQUENT_DAILY_NEW` | 12 | true-new frequent starts per UTC day after the ordinary budget refused; learner picks not counted |
| `FREQUENT_NEW_PER_PASS` | 4 | frequent starts per intake pass (one pass per reviewed session) |
| `FREQUENT_DAILY_REINTRO` | 6 | suspended frequent leeches reintroduced per UTC day, most frequent first |
| `FREQUENT_BOX1_LIMIT` | 40 | frequent words in Box 1 at which both close |
| `FREQUENT_ACQUIRING_RATIO` | 3 | frequent acquiring words interleaved per 1 other word (was 1:1 until 2026-12-06) |
| `FREQUENT_LEECH_MAX_DELAY_DAYS` | 3 | longest wait after suspending a frequent leech |
| `ACQUIRING_RESERVED_SLOT_FRACTION` | 0.4 (was 0.3) | base cards reserved for due acquiring words |

The check sits in `start_acquisition()`, so every caller gets it. The reserved acquiring
cards alternate frequent and other words. Strict main-lane FSRS due >= 750 closes the
allowance; the two-day accuracy floor closes the intake pass. Rollback:
`ALIF_FREQUENT_WORD_INTAKE=0`. Experiment log "2026-11-25 (6)".

#### Established-Lapse Recovery Lane (2026-07-26)

The live selector policy is `r1_established_lapse`. It starts with the exact S0
selection and mandatory acquisition repetitions, then may replace at most one
later maintenance card with a currently due Relearning word when the word's
**latest** non-acquisition rating-1 event had pre-card stability of at least
seven days. This separates a once-established memory lapse from a fragile
Box-1/early-FSRS repeat failure.

The swap is allowed only when the complete returned workload stays
non-regressing: same card count, no lower total/base due-word count, no lower
total/base canonical creditable-word breadth, no greater acquisition-repeat
liability, no lower sentence quality, and no near duplicate. Function words,
proper names, and duplicate canonical variants cannot inflate the breadth
guard. The full live selection and cold-filtered speculative selection must
both pass. The five-card
oldest/high-priority opening, exact-surface cards, passage cards,
acquisition-due cards, and cold words requiring an intro are protected. Cold
status uses the same canonical, counter-aware helper as speculative response
filtering.

This lane does not replace retry-v2. Retry-v2 provides the rapid few-minute
retest of the failed sentence; the selector lane improves later delivery of
older FSRS lapses without adding cards. Primary and collateral labels have no
effect on this lane's validity or eligibility. The later low-energy overlay
classifies only clean, far-early mature collateral as exposure rather than a
scheduled review.

#### Low-Energy Maintenance Overlay (2026-09-03)

`low_energy_maintenance_v1` keeps the visible 30-card habit but changes the
allocation and evidence mix:

- ordinary automatic cards are rejected when **more than four actionable due
  canonicals** appear anywhere in the sentence. The actionable set is captured
  before focus-cohort/frequency-lane filtering, so off-lane due collateral cannot
  escape the ceiling;
- the independent 2026-08-28 switch continues to exclude automatic
  `source="passage"` maintenance cards at every main, rescue, and fill query.
  It is held constant during v1, not controlled by the experiment flag;
- eligible due candidates receive a transparent history-risk multiplier derived
  from recent failure, lifetime failure, lapsed/acquiring state, overdue pressure
  relative to stability, and distributed-success deficit. The opening sort uses
  this risk before overdue age/frequency while the experiment is active;
- at most one recent named confusion may reserve an already-existing eligible
  reading sentence. It targets the failed due lemma in a different sentence,
  omits the named confusor, contains no cold word, and adds no card;
- `selection_diagnostics` exposes policy version, active flag, intro and density
  ceilings, maximum actionable due count, breaches, and selection-reason counts
  for checkpoint analysis.

The single experiment switch is `ALIF_LOW_ENERGY_MAINTENANCE_EXPERIMENT=0`;
absent or true activates v1. It does not change the independent passage switch.
See
`research/low-energy-maintenance-experiment-2026-09-03.md` for baseline,
checkpoints, and danger signals.

#### Whole-Sentence Near-Duplicate Veto (2026-04-27)

Per-word scaffold decay isn't enough when two sentences for the same target word share their
entire lemma set (e.g. `صَامَ المُسْلِمُونَ رَمَضَانَ كُلَّهُ` vs.
`يَصُومُ المُسْلِمُونَ شَهْرَ رَمَضَانَ كُلَّ سَنَةٍ`). A second hard veto applies in both the
greedy cover loop and the acquisition-repetition loop:

```
JACCARD_VETO_THRESHOLD = 0.7
veto if |cand_lemmas ∩ prior_lemmas| / |cand_lemmas ∪ prior_lemmas| ≥ 0.7
```

Vetoed candidates are removed from the pool entirely; the next-best candidate is picked. The
veto fires after the greedy pick, so it doesn't affect scoring math — it only blocks selection.
Cost: a target word may end up with fewer total exposures in a session if all its candidate
sentences are mutually near-duplicate; that's the desired tradeoff (variety > raw count).

#### Never-Reviewed Boost

Acquiring words with `times_seen == 0` OR zero accuracy (`times_correct == 0`) get a
`NEVER_REVIEWED_BOOST` (5.0x) multiplier on sentences that target them. Without this,
dedicated single-target sentences for new words consistently lose the greedy scoring
competition against multi-word FSRS sentences (`(3^1.5) = 5.2` vs `(1^1.5) = 1.0`),
causing words to sit in box 1 with zero reviews for days or weeks.

The zero-accuracy extension (2026-03-21) fixes a starvation bug where words reviewed once
incorrectly lost the boost but still couldn't compete — e.g. أمر stuck 31 days with only
2 reviews.

#### Combined Scoring Formula

```
score = (due_coverage ^ 1.5) × dmq × gfit × diversity × freshness × source_bonus × session_diversity × never_reviewed_boost × overdue_boost
```

### Variant Resolution

Sentences may contain variant forms (e.g., كتابي "my book" is a variant of كتاب
"book"). The session builder resolves variants to their canonical lemma for
**scheduling** purposes only:

```
Sentence contains word with lemma_id=42 (variant)
Lemma 42 has canonical_lemma_id=17 (canonical)
effective_id = 17 (used for: due checking, stability, knowledge_state)
WordMeta.lemma_id = 42 (original — used for: display, word-lookup on tap)
```

This ensures sentences with variant surface forms correctly satisfy the scheduling
requirements of their canonical lemma, while tapping a word always shows the
correct word details (not the canonical form).

**Variant detection has three layers of protection:**
1. Root check — rejects candidate pairs with different `root_id` (cheapest, catches worst errors)
2. LLM confirmation — Gemini Flash evaluates same-root candidates (handles subtler cases)
3. Display fix — `WordMeta.lemma_id` uses original lemma regardless (defense-in-depth)

---

## 9. Review Processing — How Ratings Flow

**Code**: `backend/app/services/sentence_review_service.py`
**Endpoint**: `POST /api/review/submit-sentence`

### Ternary Rating System

The user rates each sentence with one of three signals:

| Signal | Meaning | Word Ratings |
|--------|---------|-------------|
| `understood` | Got the whole sentence | All words → rating 3 (Good) |
| `partial` | Got some, missed some | Missed → 1, Confused → 2, Rest → 3 |
| `no_idea` | Didn't understand at all | All words → rating 1 (Again) |

### Front-Phase Word Marking

During the "front phase" (before revealing the answer), the user can:
- **Tap** a word to look it up → automatically marked as **missed** (rating 1)
- **Triple-tap** on back phase to cycle: off → missed (red) → confused (yellow) → off

### Complete Review Flow

```
User submits: {sentence_id, comprehension_signal, missed_lemma_ids, confused_lemma_ids}
    │
    ▼
┌─────────────────────────────────────────────┐
│ 1. Collect all word lemma_ids from sentence  │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ 2. Categorize each word                      │
│    • Function word? → SKIP (no FSRS credit)  │
│    • Variant? → Redirect to canonical        │
│    • Encountered? → SKIP (needs intro first) │
│    • Acquiring? → Route to acquisition       │
│    • Suspended? → SKIP                       │
│    • Normal? → Route to FSRS                 │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ 3. Determine per-word rating                 │
│    Based on comprehension_signal +           │
│    missed/confused lists                     │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ 4. Submit reviews                            │
│    • Acquiring → submit_acquisition_review() │
│    • FSRS → submit_review()                  │
│    • Dedup after variant→canonical redirect  │
│    • Track variant_stats_json on canonical   │
└──────────────────┬──────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────┐
│ 5. Post-review checks                        │
│    • Leech check for every rated word        │
│    • Grammar exposure recording              │
│    • Update sentence.times_shown             │
│    • Update sentence comprehension/shown_at  │
└─────────────────────────────────────────────┘
```

### All Words Produce Evidence; Fragile and Due Words Get Full Credit

Every non-function word in a reviewed sentence remains observable and records an
encounter plus exact-token evidence. Ordinarily it also gets a full review. During
`low_energy_maintenance_v1`, `credit_type` participates in one deliberately narrow
exception: a clean, not-due, `known` reading collateral at R≥0.97 is exposure-only.
It does not move FSRS or canonical accuracy counters. All primary, due, fragile,
failed, acquisition, and listening evidence retains full scheduling credit.

### Exact-Surface Retrieval Pilot (2026-07-09)

**Code**: `surface_form_experiment.py`, `sentence_review_service.py`,
`sentence_selector.py`

A yellow mark (`was_confused=true`) says the canonical lemma was familiar but its displayed
form was not retrieved. For reading-mode, non-acquisition FSRS yellows with a non-trivial
conjugation/inflection and a different reviewable sentence in inventory, Alif assigns a
deterministic 50/50 episode under
`variant_stats_json["__exact_surface_v1"]`.

- Control keeps ordinary sentence selection.
- Treatment reserves at most one normal session slot when the canonical lemma is already
  due, chooses a different non-passage sentence containing exactly the failed normalized
  surface, and makes that lemma primary.
- It never creates an extra card, advances a due date, changes the submitted rating, or operates in
  listening/acquisition mode. Treatment pauses during leech re-acquisition.
- Both arms record the first later primary reading result in any form (intention-to-treat
  safety endpoint) and the first exact-form primary result in a different sentence.
- A lemma may have only one unresolved episode at a time, so treatment delivery for one
  surface cannot become the outcome of a concurrent control episode for another surface.
- Citation forms, pure article/proclitic differences, ambiguous multi-form cards, explicitly
  failed LLM sentences, and duplicate lemma-form episodes are excluded.
- Undo removes an undone trigger or reopens an undone endpoint.

The canonical lemma remains the only scheduling unit; this pilot changes sentence
representation, not the SRS state machine. See
`research/analysis-2026-07-09-return-recovery-next-phase.md` for power and stop rules.

### Token-Isolated Form/Tashkeel Recovery (2026-08-11)

**Code**: `form_recovery_service.py`, `sentence_review_service.py`,
`sentence_selector.py`, `material_generator.py`

Word-evidence protocol v3 extends optional failure causes to red as well as
yellow tokens and validates the complete token ledger before scheduling. A
partial-review canonical is protected only when every mapped occurrence is
present and every failed occurrence is explicitly explained solely by a
non-trivial unfamiliar form and/or by missing tashkeel that was genuinely
hidden on a stored vocalized token. Any retrieval lapse, mix-up, absent cause,
invalid row, unexplained failing sibling, or whole-card `no_idea` keeps the
ordinary canonical lapse.

For protected established words, `ReviewLog.rating` remains the learner's 1/2
and the event remains outside canonical `times_seen`/`times_correct`, while the FSRS card receives genuine
Hard (`fsrs_rating_applied=2`) instead of Again. Protected acquiring words stay
in their current box and cannot graduate. Metadata is stamped
`form_recovery_policy_version=form_recovery_v1`; protected rows are excluded
from leech, recent-lapse/scaffold, root-failure, mnemonic-generation, and rapid
re-test signals.

`mixed_up` is lexical rather than form-local evidence. A protocol-v3 yellow
token explicitly labelled `mixed_up` retains product rating 2, `was_confused`,
the token ledger, and any named confusion pair, but is stamped
`mixed_up_total_lapse_v1`. Established words continue through the rating-2
assisted-lapse policy (FSRS Again); acquiring words apply effective rating 1 and
reset to Box 1. Naming the competing word is useful for later contrastive
teaching but is not required for the scheduling override. If `mixed_up` appears
beside a form/tashkeel cause, it blocks form protection and the total-lapse rule
wins. A plain yellow without `mixed_up` retains ordinary acquisition Hard.

The exact vocalized surface, normalized surface, diacritic-aware morphology
family, cause, token, sentence, and review are stored under
`variant_stats_json["__form_recovery_v1"]`. Two later green token judgments in
distinct sentences resolve the episode; missing-tashkeel successes count only
when the front again hid the stored marks. Undo removes trigger/outcome evidence
and reopens a resolution when necessary.

Since 2026-12-18 a clean exposure-only reading (strong, not-due collateral, no ReviewLog row)
also counts as a success, and undo removes it by `client_review_id`. A success must show the
same form (a leading و/ف is ignored) or the same stored form key; a family without a key, such
as "some present tense", proves nothing. Forms underlined on printed pages open the same
episodes through `scripts/log_page_findings.py`. `services/form_patterns.py` groups open forms
by pattern for reports and page writing; it has no scheduling effect.

Recovery remains workload-neutral. The selector may reserve at most one
already-eligible ordinary sentence that covers normal due work and contains an
open recovery exact surface (or, secondarily, its form family) as collateral.
It never makes the recovering lemma due, creates a card, or expands the session.
When fewer than two non-trigger exact-form sentences exist, the background warm
cache adds the fully vocalized surface to its normal validated generation queue;
there is still no LLM call during session construction. This corrective ledger
is deliberately separate from the randomized `__exact_surface_v1` pilot.

### Undo System

Every review creates a pre-review snapshot stored in `fsrs_log_json`:
```json
{
    "pre_card": {...},
    "pre_times_seen": 5,
    "pre_times_correct": 3,
    "pre_knowledge_state": "learning"
}
```

`POST /api/review/undo-sentence` restores this snapshot, rolls back the FSRS state, and
removes/reopens any exact-surface pilot or form-recovery trigger/outcome written
by the deleted ReviewLog.

---

## 10. Sentence Pipeline — Generation, Validation, Retirement

### Generation

**Code**: `backend/app/services/sentence_generator.py`, `material_generator.py`

Sentence generation stays off the live session-build critical path. The
production default is the bounded legacy batch pipeline with Claude Sonnet for
Arabic generation and the shared Haiku-tier path for audits; the experimental
self-correct generator remains opt-in through `ALIF_USE_LEGACY_BATCH=0`.

**Single-target** (7-attempt retry loop):
```
For each target word:
    1. Build vocabulary context (known words as available scaffold)
    2. Request 1-2 sentences from LLM with:
       - Full diacritics required
       - Difficulty hint (simple/beginner/intermediate)
       - max_words limit (5-14, based on word maturity)
       - Rejected words from previous failures
    3. Rule-based validation:
       - Tokenize → strip diacritics → strip clitics → match known forms
       - Check target word is present
       - Check comprehensibility threshold
    4. Haiku-tier quality review gate (Codex-first, then Claude/API fallback):
       - Checks naturalness (would a native speaker say this?)
       - Checks translation accuracy
       - Generation fails closed; maintenance distinguishes retryable provider failure
    5. On failure: feed validation errors / quality review feedback as retry prompt
    6. Store: Sentence + SentenceWord entries + optional TTS audio
```

**Multi-target** (groups of 2-3 words, 3-attempt retry loop):
```
1. Group words via group_words_for_multi_target():
   - demand-weighted by tier, due age, existing sentence count, and needed count
   - avoids same-root and near-identical written-form pairs
   - prefers root-diverse compatible pairs; triples only when coherent
2. Request 4 sentences from LLM, each must include ≥2 exact target forms
3. Validate via validate_sentence_multi_target():
   - At least 2 targets found AND no unknown content words
4. Assign Sentence.target_lemma_id to target with fewest existing sentences
5. All found targets get SentenceWord.is_target_word=True
6. Falls back to single-target if multi-target fails
```

Multi-target is tried first in both on-demand and cron paths. Benefits: fewer LLM
calls, denser review material, natural cross-reinforcement between words.

### Dynamic Difficulty

`get_sentence_difficulty_params()` adjusts sentence complexity based on word maturity:

| Stage | Condition | max_words | Difficulty |
|-------|-----------|-----------|------------|
| Brand new | <2h since intro, seen <3x | 7 | simple |
| Same-day | <24h, seen <6x | 9 | simple |
| First week | <7d, seen <10x | 11 | beginner |
| Established | ≥7d or seen 10+x | 14 | intermediate |

### On-Demand vs Pre-Generated

Three paths maintain sentence availability:

1. **Background warm cache (primary)**: every live non-prefetch session schedules
   `warm_sentence_cache()`, which prepares multi-target material for acquiring
   rescue, focus-cohort deficits, likely introductions, and recency-exhausted
   words. The 3-hourly `update_material.py` run is maintenance-only in
   production (`--max-step-a-sentences 0`); `refill_due_deficit.py` separately
   covers FSRS-due words outside the focus cohort with zero reviewable material.
   The safety cap is 2,000 active sentences and Step 0 retires toward 1,950.

2. **Speculative prefetch generation only**: `build_session()` can generate when
   `skip_on_demand=False`, but live user requests pass `skip_on_demand=True` for
   a DB-only response. Uncovered words are skipped for that response and filled
   by background warming for a later session.

3. **Pre-warming**: `POST /api/review/warm-sentences` (triggered by frontend at 3 cards
   remaining) pre-generates sentences for focus cohort gaps and likely introductions
   in the background. Sentences persist in DB for reuse by future `build_session()` calls.

**Philosophy**: the persisted, verified pool is the user-facing source of
truth. Background generation uses current learner state to keep that pool
fresh; session build itself remains fast and contains no LLM call.

### Validation

**Code**: `backend/app/services/sentence_validator.py`

Rule-based validation pipeline:
1. Tokenize Arabic text
2. Strip diacritics (fatha, damma, kasra, sukun, shadda, tanwin)
3. Strip clitics:
   - Proclitics: و، ف، ب، ل، ك، وال، بال، فال، لل، كال
   - Enclitics: ه، ها، هم، هن، هما، كم، كن، ك، نا، ني
   - Taa marbuta: ة → ت
4. Match against known forms (lemma_ar_bare + forms_json entries)
5. ~80 function words (from `FUNCTION_WORD_GLOSSES`) treated as always-known

**Generation-time quality gate**: rule-based validation is necessary but not
sufficient. `material_generator.batch_generate_material()` now runs
`review_sentences_quality()` after deterministic validation, mapping
verification, correction application, and empty-gloss filtering, but before DB
write. A batch sentence is stored only when Claude Haiku marks it both natural
and translation-correct; rejections are logged as `batch_quality_rejected`.
This mirrors the quality gate already used by `sentence_generator.py` and keeps
grammar/orthography/translation errors out of the active pool before review.
(Added 2026-05-10 after retiring 47 quality-scan failures from that day's LLM
pool.)

### Scoped Authentic-Corpus Preparation and Activation

**Code**: `backend/app/services/corpus_enrichment.py`,
`backend/scripts/update_material.py --only-corpus-enrichment`

Imported `book`/`corpus` rows are prepared separately from generated material:

1. A required exact `kind` and/or sentence-ID scope is applied; when both are
   supplied they intersect. A bounded, scope-specific cursor scans at most
   `min(200, 4 × limit)` rows per pass so low-ID failures cannot starve the rest.
2. Deterministic preflight remaps prospective text before any external call and
   exposes ambiguity, clitic, changed-mapping, and inventory risks. Guaranteed
   inventory failures are skipped. Corpus preparation never creates lemmas.
3. Lifecycle timestamps are explicit and non-reviewable: Jan 1, 2000 is the
   transient claim; Jan 2 is a durable inventory/mapping blocker; Jan 3 is a
   durable completed naturalness/translation rejection. Ordinary rescue may
   retry Jan 1 but not Jan 2/3. A Jan-2 retry requires exact IDs and
   `--corpus-retry-blocked` after separately reviewed source/inventory curation.
4. Claimed rows receive letter-preserving substantial tashkīl and faithful
   English. Naturalness/translation QA runs early; unavailable or malformed
   results release only the affected row, while a completed failure becomes
   Jan 3. Full vocalized/hamza-preserving Arabic identity is preferred before
   lossy normalization.
5. Contextual mapping verification requires an explicit verdict for every row
   and ambiguity. Missing, duplicate, malformed, or contradictory verdicts
   retry only that row. Corrections resolve existing lemmas only.
6. Final mappings and exactly one canonical content target are written only if
   compare-and-set still owns the Jan-1 claim; a lost claim cannot overwrite
   concurrent work. A successful preparation is current, QA-passing, and still
   inactive.
7. Activation is a second, mutually exclusive invocation with preparation set
   to zero (default 0, hard max 20). It reloads canonical demand immediately
   before visibility, skips acquiring/no-FSRS-demand rows, obeys the active-pool
   ceiling, and never retires material.

From `backend/`, preparation and any later activation use separate commands:

```bash
.venv/bin/python scripts/update_material.py --only-corpus-enrichment --kind momo_book --corpus-limit 20 --corpus-activate-limit 0
.venv/bin/python scripts/update_material.py --only-corpus-enrichment --kind momo_book --corpus-limit 0 --corpus-activate-limit N
```

The second command is not currently actionable: production is exactly at the
default 1,950 ceiling, so activation capacity is zero. The rehearsal used a
disposable working copy derived from the immutable July 28 snapshot: rows 52182
and 52316 prepared, 52352 was terminally rejected for naturalness, nothing
activated, and learner tables stayed unchanged. A full 243-row *Momo* replay
found 235 inventory-complete; the other eight contain nine standalone
OCR-spaced `و` tokens and need separately confirmed source normalization, not
vocabulary backfill.

PR #232 itself was a code-only release. PR #234 subsequently curated exactly
three reviewed dictionary-only scaffold gaps (`كُلِّيّ`, `إِلٰه`, `فَعَلَ`)
with no learner, frequency-core, sentence-mapping, preparation, or activation
side effects. The cron wrapper still does not opt into Step A2; all 243 *Momo*
rows remain inactive, untranslated, mapping-unverified, and
quality-unreviewed. Any Jan-2 retry/preparation remains an exact, separately
confirmed command, and activation remains a later capacity decision.

### Pipeline Cap & Due-Date Tiered Allocation

**Due-date tiers** (`app/services/pipeline_tiers.py`): Instead of flat per-word sentence
targets, words are classified into urgency tiers based on when they're next due:

| Tier | Due within | Backfill target | Cap floor | Rationale |
|------|-----------|-----------------|-----------|-----------|
| 1 | 12h (or overdue) | 3 | 2 | Today's sessions |
| 2 | 12-36h | 2 | 1 | Tomorrow's sessions |
| 3 | 36-72h | 1 | 0 | Cron fills before due |
| 4 | 72h+ / unknown | 0 | 0 | JIT fills when needed |

This prevents large word imports from permanently filling the pool. With 295 acquiring
words, only ~200 are due within 12h (tier 1), requiring ~600 sentences. Pool size is
bounded by review urgency (tier 1-3 word count ≈ 200), not total vocabulary. As
vocabulary grows, most words sit in tier 4 (72h+) where they need zero sentences.

**Tier-based lifecycle** (`rotate_stale_sentences()` in `material_generator.py`):
Two retirement paths run on every warm cache call:
1. **Tier-4 excess**: sentences for words not due for 72h+ are retired (shown ones
   immediately, never-shown ones after 24h). Floor is 0 — tier-4 words keep nothing.
2. **Scaffold staleness**: sentences where all scaffold words are fully known (no
   acquiring cross-training value) are retired down to their tier floor.
Floor per word is tier-based only (no min_active override): tier 1 ≥ 2, tier 2 ≥ 1,
tier 3-4 ≥ 0.

**Last-reviewable-sentence guard (2026-06-03)**: the per-target floor above protects
only a sentence's *target* word. A `known`/`learning`/`lapsed` word that appears only
as *collateral* could lose its last reviewable sentence when that sentence was retired
for its target's sake, dropping the word into the due-coverage deficit. Both retirement
paths (`rotate_stale_sentences.py` and Step 0 cap enforcement) now skip retiring a
sentence when it is the last reviewable one covering **any** FSRS word it contains
(target or collateral), via `reviewable_coverage_counts()` in `sentence_eligibility.py`.
The complementary recovery path — `salvage_due_dense_inactive_sentences` — reactivates a
single-coverage retired sentence for a word currently in deficit (0 reviewable
sentences); previously it required ≥2 due-word coverage and stranded single-coverage
known words. See experiment-log 2026-06-03.

**Safety valve** (`update_material.py` Step 0): Hard cap of 2000 active sentences.
Should never bind under normal operation — tier lifecycle keeps the pool at ~600-800.
Step 0 retires down to `2000 - CAP_HEADROOM` (1950) if ever triggered. Unshown book
sentences (`source="book"`, `times_shown=0`) are exempt from both Step 0 and
`rotate_stale_sentences.py` — they're managed by the page-based reactivation step
(G1b) and must be shown at least once before becoming eligible for retirement.
Since 2026-12-01 Step 0 retires sentences containing a `reading_support`/`parked` word
first, without the per-target floor or the last-reviewable-sentence guard: they can never
be reviewed, so retiring them lowers no word's reviewable coverage. Before that the guard
(which reads 0 reviewable coverage for a reading-support word) kept ~600 of them, the pool
sat at the cap, and Step 0 retired reviewable never-shown sentences that warm cache then
regenerated (experiment-log 2026-12-01).

**Warm cache** (`warm_sentence_cache()`) fills gaps for tier 1-2 words and likely
intro candidates, but it no longer runs tier lifecycle rotation. Rotation belongs
to `update_material.py` under the shared material-update flock; warm cache checks
that same lock and skips with `reason="material_update_active"` while cron/manual
backfill is active. No cap check gates generation — only the 2000 safety valve.
Gap detection uses tier-based targets. Gap words sorted by tier urgency so the
MAX_RECENCY_EXHAUSTED (20) budget goes to most urgent words first.
(Evolution: 2026-02-23 initial, 2026-02-24 raised cap 600→800, 2026-03-03 tiered
allocation, 2026-03-10 protect never-shown, 2026-03-10 tier-based lifecycle replaces
fixed cap, 2026-05-07 warm-cache/update-material lock coordination)

**Generation paths (current, since 2026-06-16).** Warm cache (above) is the **primary
bulk generator** — it runs after every non-prefetch session and targets the focus
cohort + acquiring-rescue + intro candidates + recency-exhausted cohort. The 3-hourly
cron runs maintenance only (Step A generation off) plus **`refill_due_deficit.py`**: it
generates for FSRS-due `known`/`learning`/`lapsed` words that have **fallen out of the
focus cohort with zero reviewable sentences** — the one case neither warm cache (cohort-
scoped) nor salvage (needs an existing retired sentence to reactivate) covers. It skips
inert (proper-name/onomatopoeia/function) and backoff lemmas, and logs likely artifacts
(verb conjugations stored as lemmas, leading-shadda display forms) for the lemma-
decomposition audit. The `material_jobs` coordinator queue (added 2026-05-12 to move
generation off the request path) was **retired from cron 2026-06-16**: it never drained
(a rescue-word flood that bypassed backoff and re-enqueued every run starved everything
else — ~3 jobs done/week vs ~70 enqueued/day) while warm cache quietly did 99% of the
work. The `MaterialJob` table + planner/worker remain dormant/reusable. See experiment-
log 2026-06-16.

**Frequency-core intake** (`update_material.py` Step C): before selecting likely
new-word candidates, cron may intake a small batch of unmapped top-core rows.
Code defaults: `DEFAULT_LIMIT = 5` rows, `DEFAULT_MAX_RANK = 1000`. **In prod
the cron wrapper at `/opt/alif-update-material.sh` (versioned at
`deploy/alif-update-material.sh`) raises these to `ALIF_FREQ_CORE_INTAKE_LIMIT=10`
and `ALIF_FREQ_CORE_INTAKE_MAX_RANK=3000`** so the supply keeps flowing once
the user has graduated past the top 1000. Step C only runs when
`ALIF_RUN_CRON_PREGENERATION=1` (also set by the wrapper) — the in-code default
is opt-in to bound LLM spend.

Intake tries deterministic existing-lemma resolution first; otherwise it only
creates high-confidence standard vocabulary through import-quality +
`run_quality_gates()`. This does not create ULK rows; it only makes safe lemmas
available to the normal `select_next_words()` → material generation → session
introduction flow. Conservative rejects are marked `needs_manual_review` and
skipped by later intake runs while still appearing as unmapped stats rows.

**Drought failure mode**: if the cron wrapper's env exports get lost (server
rebuild, manual edit), Step C goes dormant. The visible symptom is `frequency_core`
intros dropping from 25–30/day to 0–5/day with **all gates still open** — the
supply is missing, not the demand throttle. Diagnosed 2026-05-13; see
`research/experiment-log.md`.

**Verb conjugation recognition** (`sentence_validator.py`): Pass 3 of
`build_lemma_lookup()` generates all standard Arabic verb conjugation forms (~33 per
verb) by applying past-tense suffixes and present-tense prefix/suffix combinations to
known verb bases. This allows the comprehensibility gate to recognize conjugated forms
(e.g., يكتبون as a known form of كتب) instead of rejecting sentences containing them.

---

## 11. Leech Management

**Code**: `backend/app/services/leech_service.py`

### Detection

A word becomes a leech when:
- `times_seen >= 5` AND **recent accuracy < 50%** (sliding window of last `LEECH_WINDOW_SIZE=8` reviews)

The leech check runs after every review, regardless of rating — the sliding window means
a *correct* review can evict an older correct one and push the window below 50%, so
skipping on rating ≥ 3 would let words escape detection indefinitely (fixed 2026-04-21).
Uses a sliding window instead of cumulative accuracy so that words can escape leech status
by improving recent performance (fixes the "leech escape trap" where accumulated historical
failures made it mathematically impossible to reach 50% cumulative accuracy).

**The missed-word lane comes first (2026-11-21, `recovery_lane_has_priority()`).** A word
with an FSRS card (`learning`/`known`/`lapsed`, not in a `leech_reintro` episode) that has
an open miss under `missed_word_recovery_v1` is not suspended until that run of misses has
`LEECH_MISSES_BEFORE_SUSPENDING_OPEN_MISS = 3` sentence or phrase misses: the first miss
plus two missed follow-ups (`OpenMiss.misses_in_run`; a run ends when the miss is closed,
word-card answers do not count). Before this, a first miss in months could suspend a word
because the window of eight reviews reaches back any length of time, and a suspended word
leaves the lane. Acquiring words and reintroduction episodes keep the plain rule. A word
whose window is below 50% with no open miss (older than the lane's 30 days, or closed) is
suspended as before.

### Lifecycle

```
Normal word → Leech detected → Auto-suspended
    │                               │
    │                         leech_suspended_at set
    │                         leech_count incremented
    │                               │
    │                         Graduated cooldown:
    │                           1st: 3 days
    │                           2nd: 7 days
    │                           3rd+: 14 days
    │                               │
    │                         Auto-reintroduced
    │                         → acquisition box 1
    │                         Stats PRESERVED (not zeroed)
    │                         Fresh sentences generated
    │                         Memory hooks ensured
    │                               │
    │                         Reintro card shows:
    │                           pattern (wazn), root family,
    │                           etymology, mnemonic
    │                           Single "Continue" button
    │                           (no self-assessment)
    │                               │
    └───────────────────────────────┘
```

**Key design decisions**:
- Stats are preserved on reintroduction for overall tracking, but leech detection uses
  a **sliding window** (last 8 reviews) instead of cumulative accuracy (2026-03-15).
  Previously, cumulative stats created an escape trap: a word with 2/7 (29%) accuracy
  needed 3 consecutive correct reviews just to reach 50%, and each failed reintroduction
  made the escape harder as the denominator grew. The sliding window lets a word escape
  by showing genuine recent improvement (e.g., 5/8 = 62.5% in the last 8 reviews).
- **Reintroduction episodes use fresh evidence only (2026-07-09)**: when the current
  acquisition episode is `leech_reintro`, the sliding window starts at
  `acquisition_started_at`. Old failures explain why treatment began; they cannot end it.
  A new suspension verdict requires at least five reviews from the current episode, including
  after Tier E graduation. This closes the observed immediate-resuspension path in which
  102/161 treated words were suspended on review one.
- **Bounded admission (2026-07-09)**: at most 8 leeches start a reintroduction episode per
  UTC day. Admission closes at actionable Box 1 ≥20, due Box 2 ≥30, or strict main-lane
  FSRS due ≥750. Box-1 headroom is enforced as capacity (19 admits one, not eight).
  Eligible words sort by lower `leech_count`, stronger effective frequency rank, then oldest
  suspension. Deferred words remain suspended and are logged; they do not consume true-new
  intake capacity.
- **Maintenance v1.1 admission yields to new words (2026-09-17)**: while
  `low_energy_maintenance_v1` is active, the Box-1 closure measures *occupancy* — every
  non-inert, non-backed-off Box-1 row whether due or not — and closes at
  `RECOVERY_BOX1_REINTRO_OCCUPANCY_LIMIT` (4, one below the true-new trigger). Reintroduced
  rows first fall due four hours after admission, so the actionable count let repeated
  same-day passes overshoot; occupancy cannot. A reintroduction therefore never by itself
  switches true-new intake into recovery. The deferral reason is `box1_occupancy`; the 8/day
  cap and Box-2/strict-FSRS closures are unchanged. Legacy rollback keeps actionable Box 1
  against 20.
- Fresh sentences are generated because the old sentences clearly didn't work for this word.
- Memory hooks (mnemonic, cognates, usage context) are generated on first failure
  (rating ≤ 2), not on word introduction. For leeches being reintroduced, hooks
  likely already exist from previous failures. If the existing mnemonic didn't prevent
  lapsing, it gets regenerated with the premium overgenerate-and-rank method.
  **NOTE (2026-05-22): mnemonic generation is DISABLED by default** (`ALIF_MEMORY_HOOKS_ENABLED`,
  off) — calibration showed mnemonic quality not reliably gateable; see
  `docs/design-principles.md`. These triggers no-op while disabled.

### Root-Sibling Interference Guard

**Code**: `word_selector.py:_get_recently_failed_roots()`

When selecting new words to introduce, the algorithm checks if any root sibling got
rating=1 in the last 7 days. If so, the word is skipped. This prevents the semantic
clustering effect (Tinkham 1993/97) where learning two similar words simultaneously
causes interference.

---

## 12. Topical Learning Cycles

**Code**: `backend/app/services/topic_service.py`

### How It Works

Words are grouped into 20 thematic domains (food, family, school, nature, etc.). The
system cycles through topics to reduce cognitive interference from mixing unrelated
vocabulary.

```
MAX_TOPIC_BATCH = 15    # words per topic cycle
MIN_TOPIC_WORDS = 5     # minimum available before auto-advancing

Topic cycle:
1. Select active topic (stored in LearnerSettings)
2. word_selector filters candidates to active topic's domain
3. Introduce up to 15 words from this topic
4. When < 5 words remain available, auto-advance to next topic
5. Topic history tracked in topic_history_json
```

### Integration with Word Selection

Topic acts as a **tiebreaker within OCR and Duolingo tiers only** (+0.3 bonus for
matching domain). Higher-priority tiers (books, stories) and lower tiers (wiktionary)
ignore the topic system entirely. Wiktionary words are ordered strictly by frequency.

---

## 13. Grammar Tracking

**Code**: `backend/app/services/grammar_service.py`

### 8-Tier Progression System

Grammar features are organized into 8 tiers (0-7), each with unlock requirements:

| Tier | Key Features | Unlock Requirement |
|------|-------------|-------------------|
| 0 | singular, masculine, present, Form I, definite article | Always |
| 1 | feminine, past, idafa, prepositions, subject pronouns | 10+ known words |
| 2 | sound plural, negation, imperative, attached pronouns | Tier 1 comfort ≥ 0.3 |
| 3 | broken plural, Form II/III, passive, active participle | Tier 2 comfort ≥ 0.35 |
| 4 | dual, comparative, Form IV/V, masdar, relative clauses | Tier 3 comfort ≥ 0.4 |
| 5 | Form VI/VII/VIII, hollow/defective verbs, conditionals | Tier 4 comfort ≥ 0.45 |
| 6 | Form IX/X, assimilated verbs, diminutive, hal clause | Tier 5 comfort ≥ 0.5 |
| 7 | nisba, tanwin, emphatic negation, oath, vocative | Tier 6 comfort ≥ 0.5 |

### Comfort Score Formula

```
comfort = (exposure + accuracy) × decay

exposure = min(log₂(times_seen + 1) / log₂(31), 0.6)   # caps at 0.6
accuracy = (times_correct / times_seen) × 0.4            # caps at 0.4
decay    = 0.5^(days_since_last_seen / 30)               # half-life 30 days
```

### Impact on Scheduling

Grammar features affect sentence selection via the `grammar_fit` multiplier (0.8-1.1)
in the session builder. They also influence the word selection algorithm via the
`grammar_pattern_score` (10% weight).

---

## 14. Listening Mode

**Code**: `backend/app/services/listening.py`

### Listening Readiness Filter

A word is "listening-ready" when its scaffold is stable enough that the user can
focus on aural recognition rather than reading:

```
times_seen >= 3    (MIN_REVIEWS_FOR_LISTENING)
stability >= 7d    (MIN_LISTENING_STABILITY_DAYS)
```

### Sentence Scoring for Listening

```
confidence = min_word_confidence × 0.6 + avg_word_confidence × 0.4
```

Per-word confidence:
| Condition | Confidence |
|-----------|-----------|
| No knowledge record | 0.0 |
| Lapsed | 0.1 |
| Seen < 3 times | 0.2 |
| Stability < 1d | 0.3 |
| Stability < 7d | 0.5 |
| Stability < 30d | 0.7 |
| Stability ≥ 30d | 0.7 + accuracy × 0.3 |

### How Listening Sessions Differ

In the session builder, listening mode applies additional filters:
- Scaffold words must be "listening-ready" (times_correct ≥ 1, last_review ≥ 3,
  last_rating ≥ 3)
- Uses `last_listening_shown_at` / `last_listening_comprehension` for recency
- No auto-introduction candidates in listening mode

---

## 15. Story Mode

**Code**: `backend/app/services/story_service.py`

### Two Paths

1. **Generate**: LLM creates micro-fiction (2-12 sentences) using known vocabulary
2. **Import**: User pastes Arabic text → morphological analysis + LLM translation

### Word Discovery Pipeline

```
Import text
    │
    ├── Tokenize and analyze morphology (CAMeL Tools)
    ├── Match against existing lemmas
    ├── Create new Lemma entries for unknown words
    │   └── source="story_import", source_story_id set
    ├── Call run_quality_gates() (finalize → variants → enrich → stamp gates_completed_at)
    ├── Detect proper nouns → mark with name_type
    ├── Create "encountered" ULK for all book lemmas without ULK
    ├── Calculate readiness_pct for the story (deduped by lemma)
    └── Function word detection (surface form + resolved lemma bare form)
```

### Completion Flow

When the user completes a story:
- Unknown words → `encountered` ULK (no FSRS card)
- Words with active FSRS cards → real review submitted (rating=3)
- Words become Learn mode candidates with priority tier 2 (+10.0)

---

## 16. Learn Mode — Manual Word Introduction

**Code**: `backend/app/services/word_selector.py`
**Endpoint**: `GET /api/learn/next-words?count=5`

### Selection Algorithm

Each candidate word is scored with a strict priority tier system plus tiebreakers:

```
total_score = frequency × 0.4
            + root_familiarity × 0.3
            + recency_bonus × 0.2
            + grammar_pattern × 0.1
            + priority_bonus     (strict tier: frequency core / book / story / source)
            + topic_bonus        (+0.3 for OCR/Duolingo matching active topic)
            + encountered_bonus  (flat +0.5)
            + category_penalty   (proper_name: −0.8, onomatopoeia: −1.0)

Priority tiers (higher ALWAYS beats lower, freq/root/grammar are tiebreakers within):
  Learner pick (snap, textbook_scan) — +320.0 (2026-11-15; above reading targets 300–310)
  Frequency core top 500     — +240.0
  Frequency core top 1000    — +210.0
  Active book words          — 200.0 − page × 2.0 (deterministic page order)
  Primary imported story     — +195.0 (explicit curriculum target; see below)
  Frequency core top 2000    — +170.0
  Frequency core top 5000    — +120.0
  Active stories (generated) — +10.0
  Duolingo                   — +6.0
  AVP A1                     — +4.0
  Wiktionary/other           — +0.0 (strictly by frequency)

Variant→canonical resolution: story/book word priorities resolve variant
lemma IDs to their root canonical via multi-hop chain following (A→B→C
resolves to C). Ensures priority bonuses reach actual introduction
candidates, which are always canonical lemmas.

Textbook OCR priority reads `user_lemma_knowledge.source` first, then
`lemmas.source`, so a lemma imported lexically from Wiktionary still receives
textbook priority when the learner actually encountered it in scanned course
material. This preserves the real frequency rank while making OCR words flow
through introduction ahead of lower-priority backfill.

Imported-story priority: an active story with `Story.source == "imported"` gets
+195 only when its metadata explicitly carries `curriculum_role="primary"`.
Generated, maintenance, and ordinary reader-visible imports keep the weak +10
`active_story` tier. Corpus frequency lists under-count genre vocabulary, so a
learner-selected target text is a stronger usefulness signal—but active status
alone proved too broad and allowed stale/unreviewed imports to displace the real
curriculum. Reader visibility and curriculum selection are intentionally separate.
Set in `word_selector.py` (`_TIER_STORY_IMPORTED`, `_active_story_lemma_ids`).
```

#### Frequency Score (40%)
```
score = 1.0 / log₂(frequency_rank + 2)
Unknown frequency → 0.02
```

Unknown or invalid frequency is deliberately a low tiebreaker. It should not
outrank words with real frequency evidence inside the same priority tier.

#### Root Familiarity Score (30%)
```
ratio = known_siblings / total_siblings

If known == 0: score = 0.0         (no bootstrapping hook)
If known == total: score = 0.1     (root fully covered, low priority)
Else: score = ratio × (1 - ratio) × 4.0

Peak when ~30-60% of root is known (sweet spot for root bootstrapping)
```

#### Recency Bonus (20%)
```
If a root sibling was introduced 1-3 days ago AND root_score > 0:
    bonus = 0.2
Else: 0.0
```

#### Grammar Pattern Score (10%)
```
For each grammar feature on the word:
    If unlocked but never seen by learner: 1.0
    If unlocked with low comfort: 1 - comfort (high value)
Average across features
```

### Introduction Flow

```
POST /api/learn/introduce {lemma_id}
    │
    ├── If suspended → reactivate (fresh FSRS card, "learning")
    ├── If encountered → start_acquisition("acquiring", box 1)
    ├── If new → start_acquisition("acquiring", box 1)
    ├── If already learning/known → return already_known=true
    │
    └── Background: generate_material_for_word()
        (up to 3 sentences + audio)
```

---

## 17. Offline & Sync

### Frontend Offline Queue

Reviews are queued in AsyncStorage when offline:
```typescript
// lib/sync-queue.ts
enqueue({type: "sentence", payload: {...}, client_review_id: "uuid"})
```

When connectivity returns, the queue flushes via `POST /api/review/sync` in bulk.
Deduplication is handled server-side via `client_review_id`.

### Session Caching

The frontend pre-fetches and caches review sessions per mode in AsyncStorage
(`lib/offline-store.ts`). Each mode (reading, listening) has its own cache.
During practice the preload downloads one queue ahead; the 30-card offline reserve
is filled only when the app goes to the background (2026-12-02). The cache is read
from memory and written behind, so answers and word taps never wait for storage.

**Cache staleness**: Sessions older than 30 minutes are skipped when loading from cache.
**In-session staleness**: If the user resumes the app after 15+ minutes of inactivity
(since last review), a background fetch runs and the fresh session seamlessly replaces
remaining cards on the next card advance. See Section 8 "Sentence Pre-Warming" for details.

---

## 18. Key Constants Reference

### Session Building (`sentence_selector.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `BOX1_MIN_EXPOSURES` | 2 | Planned box-1 sentence exposures per session; rating-1 retries are separate and uncapped |
| `BOX2_MIN_EXPOSURES` | 2 | Min times a box-2 (consolidation) acquiring word should appear per session — lowered from 4 → 2 on 2026-05-04 |
| `MIN_ACQUISITION_EXPOSURES` | 2 | Legacy alias for `BOX1_MIN_EXPOSURES` (kept for out-of-tree callers) |
| `MAX_ACQUISITION_EXTRA_SLOTS` | 15 | Max extra cards for acquisition repetition |
| `MAX_AUTO_INTRO_PER_SESSION` | 5 | Per-call cap on auto-intro words |
| `DAILY_AUTO_INTRO_TARGET` | 2 active / 30 rollback | Daily cap for automatic new-word introductions; resolved from `learning_policy.py` |
| `DAILY_INTRO_CAP` | 2 active / **8 under `novel_sprint_v1`** / 30 rollback | Maximum true-new daily budget enforced inside `start_acquisition()` for every path. `acquisition_episode_kind='leech_reintro'` bypasses without overwriting provenance; overload can lower the effective cap |
| `RECOVERY_BOX1_UNREVIEWED_LIMIT` | 5 | Overload trigger: protected never-reviewed plus actionable due previously-seen Box-1 words at or above this count switch intros to earned-budget mode |
| `RECOVERY_BOX1_UNSERVED_ACTIVE_DAYS` | 7 (maintenance only) | A due Box-1 word that stayed due through this many distinct UTC days with primary reading cards is excluded from the Box-1 trigger and reintroduction occupancy. It stays acquiring, due, and selectable; inactive days never qualify |
| `RECOVERY_BOX1_REINTRO_OCCUPANCY_LIMIT` | 4 (maintenance only) | Leech reintroduction admission closes at this Box-1 occupancy (due or not), one below the true-new trigger |
| `RECOVERY_BOX2_DUE_LIMIT` | 30 | Overload trigger: due Box-2 acquiring words at or above this count switch intros to earned-budget mode |
| `RECOVERY_MIN_SENTENCES_FOR_ANY_INTRO` | 40 (**20** under `novel_sprint_v1`) | In recovery mode, no net-new acquisition before this many same-day primary reading cards |
| `RECOVERY_MIN_SENTENCES_FOR_FULL_BUDGET` | 100 (**60** under `novel_sprint_v1`) | In recovery mode, allow the full earned budget only after this many same-day primary reading cards |
| `RECOVERY_MID_INTRO_BUDGET` | 1 active / **4 under `novel_sprint_v1`** / 8 rollback | Recovery-mode budget after the 40-primary-card threshold with acceptable accuracy |
| `RECOVERY_FULL_INTRO_BUDGET` | 2 active / **8 under `novel_sprint_v1`** / 30 rollback | Recovery-mode budget after 100+ primary reading cards and ≥85% primary accuracy (= active `DAILY_INTRO_CAP`) |
| `RECOVERY_LOW_ACCURACY_FLOOR` / `RECOVERY_GOOD_ACCURACY_FLOOR` | 0.80 / 0.85 | Primary-reading accuracy gates. <80% pauses intros; 80–85% keeps the mid budget; ≥85% can unlock the full budget after enough card practice |
| `INTRO_NEW_CARDS_PER_SESSION` | 6 | Per-session cap on first-time intro cards in `_build_intro_cards` and on cold-promoter promotions in `_ensure_session_words_have_intro_state` (2026-05-15) |
| `HIGH_ACCURACY_INTRO_BACKLOG_CAP` | 200 | Acquiring-pipeline cap used at ≥90% recent accuracy during the 30/day trial |
| `MID_ACCURACY_INTRO_BACKLOG_CAP` | 120 | Acquiring-pipeline cap used at 80-90% recent accuracy |
| `INTRO_RESERVE_FRACTION` | 0.3 | Fraction of session slots reserved for new words during the aggressive trial |
| `AUTO_INTRO_ACCURACY_FLOOR` | 0.70 | Pause auto-intro if accuracy below this |
| `PIPELINE_BACKLOG_THRESHOLD` | 80 (base) | Suppress reserved intro slots when acquiring count exceeds this. Dynamic: 200 at ≥90% accuracy, 120 at ≥80%, 80 otherwise |
| `LOW_TIER_BLOCK_BACKLOG` | 60 | Block low-tier sources (wiktionary, story_import, manual, flag_autocreate, unsourced) from auto-intro when box-1 acquiring count exceeds this |
| Adaptive intro bands | 0→3→5 | Slots at <70%/70-85%/≥85% accuracy |
| `SESSION_SCAFFOLD_DECAY` | 0.5 | Per-appearance multiplier for scaffold words already in session |
| `OLDEST_DUE_FIRST_BLOCK` | 5 | Max early selections reserved for oldest-overdue due words before normal greedy cover |
| `SLOW_LANE_SESSION_FRACTION` | 0.10 | Max share of session budget spent on low/null-rank artifact slow-lane debt |
| `MAIN_LANE_MAX_RANK` | 5000 | Frequency-core/proxy-rank cutoff that keeps due words in the main lane |
| `JACCARD_VETO_THRESHOLD` | 0.7 | Hard veto: skip candidate sentence if lemma-set Jaccard ≥ this with any prior selection (2026-04-27) |
| `FAST_GRAD_INTRO_GAP` | 10 min | Correct reviews inside this post-intro window count as exposure but cannot promote Box 1→2 or graduate (working-memory guard, expanded 2026-05-17) |
| `FAST_INTRO_RETRY_INTERVAL` | 30 min | Retry interval for correct Box 1 reviews blocked by `FAST_GRAD_INTRO_GAP` |
| `RETEST_CREDIT_GAP` | 30 min | Quiz-mode (checkpoint/wrap-up) success within this gap of a rating-1 review cannot promote a box, graduate, or count in the leech window (rapid re-exposure experiment, 2026-07-25) |
| `NEVER_REVIEWED_BOOST` | 5.0 | Score multiplier for sentences targeting acquiring words with 0 reviews OR 0% accuracy |
| `LAPSED_BOOST` | 3.0 | Score multiplier for sentences targeting any due word in `lapsed` state — drives aggressive re-exposure after a miss |
| Reserved base cards | 30% + 40% | Before the greedy pass, up to 30% of base cards go to open misses (`missed_word_recovery_v1`, scoped to book main-lane words `book_rank <= 2,000` + reading picks via `ALIF_MISSED_RECOVERY_MAIN_LANE_ONLY=1` since 2026-12-06) and up to 40% to due acquiring words (30% until 2026-11-25; interleaved 3:1 frequent vs. other since 2026-12-06) (`acquiring_reserved_v1`); card score is coverage ** 1.5, so without the reserve a full stock of 4–6-due-word cards takes every slot (2026-11-20). Default selector policy only |
| `ESTABLISHED_LAPSE_MIN_PRE_STABILITY_DAYS` | 7 days | Latest non-acquisition rating-1 pre-card stability required for the one-slot established-lapse recovery lane |
| Live selector policy | `r1_established_lapse` | S0 plus at most one workload-neutral later-slot established-lapse swap; rollback is `s0` |
| `OVERDUE_ESCALATION_DAYS` | 0.5 | Start boosting score after this many days overdue |
| `OVERDUE_ESCALATION_MAX` | 6.0 | Max score multiplier for severely overdue words (linear ramp over 14 days) |
| FSRS package | `6.3.1` exact | Scheduler defaults are model state; exact pin plus per-review library/parameter hash prevents silent compatible-release drift |
| FSRS `desired_retention` | 0.90 maintenance / 0.95 rollback | `standard_scheduler()` in `fsrs_service.py` selects it from the maintenance switch for ordinary reviews and graduation initialization. 0.95 scheduled a mature card at ~40% of its stability; at 0.90 it waits the full stability. Changed 2026-09-17 after six weeks of due reviews showed FSRS calibrated up to 14 days late but recall of 65% (predicted 79%) beyond, with 22% of due reviews that late. Supersedes the 2026-07-26 hold, whose "recall trails prediction" premise now holds only in that backlog bucket |
| Assisted-lapse `desired_retention` | 0.90 | Rating-2-only target with no relearning steps; standard scheduler parameters remain unchanged |
| `MAX_UNKNOWN_SCAFFOLD` | 2 | Max unknown non-target words per sentence (prevents overwhelming density) |
| `MAX_DUE_WORDS_PER_SENTENCE_CARD` | 6 | Active low-energy ceiling across all actionable due canonicals present, including off-cohort/off-lane collateral Raised from 4 on 2026-11-18 (learner chose denser cards) |
| `TRIVIAL_COLLATERAL_RETRIEVABILITY` | 0.97 | Minimum current R for a clean, known, not-due reading collateral to become exposure-only |
| `CONFUSION_CONTEXT_WINDOW_DAYS` / `MAX_CONFUSION_CONTEXT_CARDS_PER_SESSION` | 14 / 1 | Window and workload-neutral reservation cap for named-confusion context rescue |
| `FRESHNESS_BASELINE` | 5 | Reviews before scaffold freshness penalty kicks in (floor 0.1) |
| `MAX_ON_DEMAND_PER_SESSION` | 10 | Reference constant (callers control actual cap via remaining session capacity) |
| `MAX_REINTRO_PER_SESSION` | 3 | Struggling word reintro card limit |
| `STRUGGLING_MIN_SEEN` | 3 | Threshold for struggling classification (seen 3+, 0 correct) |
| `REINTRO_SHOWN_COOLDOWN_HOURS` | 20 | Suppress another struggling-reintro card for a lemma after its `/reintro-result` ack stamped `experiment_intro_shown_at` (2026-07-20; a word had repeated 9× in 3 days with several sessions/day) |
| `RESCUE_RESERVED_SLOTS` | 2 | Of the 6 `INTRO_NEW_CARDS_PER_SESSION` slots, guarantee this many to rescue re-teach cards when rescue candidates exist — a large explicit import otherwise fills all slots with new cards for weeks (2026-07-20) |
| Comprehensibility threshold | 60% | Min known scaffold words to show sentence |
| Unknown scaffold cap | 2 | Hard cap on unknown non-target words per sentence |
| Acquiring box-1 excluded | stability < 0.5 | Box-1 words don't count as "known" scaffold |
| Encountered excluded | — | Merely seen words don't count as "known" scaffold |
| Fresh-today excluded (2026-05-15) | acquired today, times_correct == 0 | Acquiring words promoted today with no successful review yet count as unknown for the comprehensibility gate. Clears after first correct review. Prevents sentences stuffed with just-promoted words from reading as comprehensible. |

### Maintenance Passage (`sentence_selector.py`)

Bundled multi-sentence "passage" cards for FSRS maintenance words. Only sentence rows authored as one cohesive `source="passage"` story (sharing a `story_id`) are bundled — standalone generated/book/corpus rows are never opportunistically grouped. Acquisition cards always stay single-sentence. Replaced the old `PASSAGE_MIN_DUE_PER_SENTENCE = 1.25` density check with explicit min/preferred due-word floors (commit `ddf3bc44`, "Require denser maintenance passage reviews", 2026-05-18).

**Temporarily suspended from sentence review (2026-08-28).** `MAINTENANCE_PASSAGE_REVIEW_ENABLED = False` excludes `source="passage"` rows from both ordinary selection and pre-generated fill/rescue selection. The matching frontend cache gate filters passage cards from sessions downloaded before the suspension, including offline sessions, without invalidating their ordinary sentence cards. Stored stories and all generation, grouping, rendering, credit, and analysis code remain intact for a later re-enable. **Automatic generation follows the same switch (2026-11-21):** `passage_generator.maintenance_passage_generation_enabled()` returns it, so warm-cache phase 3e and `maintain_short_story_supply.py` generate nothing while review is off (764 passage sentences had been generated and never shown between September and 20 November). Manual seeding scripts still work.
This independent suspension is held constant during `low_energy_maintenance_v1`;
rolling back that experiment does not re-enable passages.

| Constant | Value | Purpose |
|----------|-------|---------|
| `MAINTENANCE_PASSAGE_REVIEW_ENABLED` | `False` | Reversible delivery switch; while false, maintenance-passage sentences cannot enter the sentence-review queue |
| `PASSAGE_MIN_SENTENCES` | 3 | Min sentences in a viable passage group (`_is_viable_maintenance_passage_group`) |
| `PASSAGE_MAX_SENTENCES` | 5 | Max sentences taken from a story when forming a passage group |
| `PASSAGE_MIN_DUE_WORDS` | 3 | Min distinct due lemmas a passage group must cover to be viable — a passage card must earn its extra reading cost with enough due reviews |
| `PASSAGE_PREFERRED_DUE_WORDS` | 4 | Sort threshold in `_maintenance_passage_sort_key`: groups at or above this due-word count rank first |
| `PASSAGE_REVIEW_STATES` | {`known`, `learning`, `lapsed`} | Only FSRS maintenance words in these states are eligible for bundled passage cards (`_is_maintenance_passage_candidate`) |
| `PASSAGE_MAX_CARDS_PER_SESSION` | 2 | Aggressive v2 experiment ceiling for reserved passage cards in reading sessions with at least 12 sentence slots; shorter sessions reserve at most one |
| `PASSAGE_MIN_TARGET_STABILITY_DAYS` | 7.0 | Automatic v2 generation targets only comfortable due lemmas, matching the supply calculation and avoiding fragile-word story bundling |
| `PASSAGE_MIN_RUNNING_WORDS` / `PASSAGE_MAX_RUNNING_WORDS` | 35 / 45 | Hard v2 running-word budget; prevents long stories from hiding low review yield behind a single card count |
| `PASSAGE_MAX_IDENTICAL_TARGET_SURFACE_USES` | 2 | Caps identical normalized target forms; any repeated selected target must use at least two mapped surface forms |

**Viability gate** (`_is_viable_maintenance_passage_group`): a group is viable iff it has ≥ `PASSAGE_MIN_SENTENCES` sentences, covers ≥ `PASSAGE_MIN_DUE_WORDS` distinct due lemmas, has at least one due-covering member, and *every* due-covering member is a maintenance-passage candidate (all its due lemmas in `PASSAGE_REVIEW_STATES`).

**Generation cap — demand-scaled** (`material_generator.py`, warm-cache phase 3e; 2026-06-03). Passages are LLM-generated in the background after sessions, so generation is throttled per rolling window. The old flat cap (`MAINTENANCE_PASSAGE_MAX_RECENT = 2` / 12h ≈ 4/day) starved the experiment (~0.5 passage cards/day shown). It's replaced by a cap that scales with the supply of due *comfortable* words, via `_maintenance_passage_window_cap(high_stability_due)`:

| Constant | Value | Purpose |
|----------|-------|---------|
| `MAINTENANCE_PASSAGE_RECENT_WINDOW` | 12h | Rolling window over which generated passages are counted |
| `MAINTENANCE_PASSAGE_MIN_STABILITY_DAYS` | 7.0 | "Comfortable": only due words with FSRS stability ≥ this count toward supply (matches the experiment-design threshold; the band passages serve best per the 2026-06-03 efficacy re-run) |
| `MAINTENANCE_PASSAGE_MIN_DUE_TARGETS` | 6 | Floor pool size; below it the cap is 0 (can't build a cohesive passage without word-salad) |
| `MAINTENANCE_PASSAGE_DUE_PER_PASSAGE` | 6 | ~one passage allowed per this many due comfortable words during the aggressive v2 experiment |
| `MAINTENANCE_PASSAGE_MAX_RECENT_FLOOR` | 2 | Cap never drops below the prior flat value when a viable pool exists |
| `MAINTENANCE_PASSAGE_MAX_RECENT_CEILING` | 12 | Upper bound on passages/window (LLM-spend safety) |
| `MAINTENANCE_PASSAGE_MAX_PER_WARM_RUN` | 3 | Bounded deficit fill per background warm-cache run, so the experiment accumulates enough material within days |

Cap = `0` if `high_stability_due < MIN_DUE_TARGETS`, else `clamp(high_stability_due // DUE_PER_PASSAGE, FLOOR, CEILING)`. In v2 (`clustered_short_stories_v2`), `passage_generator.py` ranks a wide pool by passage-coverage debt, restricts automatic targets to stability ≥7 days, rotates 24 story shapes, and selects exactly three semantically connected due targets so every accepted story also clears the selector's three-due-word delivery floor without a fourth-word coherence penalty. Controlled batches use one Codex planning pass to partition that pool into disjoint, storyable triples before generation. One story in every three is morphology-focused. New drafts default to three sentences and must fit 35–45 mapped running words. Any selected target that repeats must use at least two normalized surface forms, no identical form may occur more than twice, and morphology-focus stories require three occurrences in three forms. Codex `gpt-5.6-sol` performs both medium-effort drafting and the independent high-effort editorial pass with no Anthropic fallback. The previous 24 passages are negative creative context; deterministic gates reject stock/generic emotional endings and near-remakes; the editor checks causal completeness, premise consistency, target senses, Arabic naturalness, adult readability, and whether the ending is earned. Rationale and baseline: `research/maintenance-short-story-v2-2026-08-01.md`. Word-level first readout and the length/layout decision: `research/analysis-2026-08-09-recovery-and-story-efficiency.md`.

### Frontend Session Staleness (`app/index.tsx`, `lib/offline-store.ts`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `SESSION_STALENESS_MS` | 30 min | Cache-level: skip cached sessions older than this |
| `STALE_IN_SESSION_MS` | 15 min | In-session: trigger background refresh after this gap since last review |

### Comprehension-Aware Recency Cutoffs

| Last Comprehension | Cooldown |
|-------------------|----------|
| `understood` | 7 days |
| `partial` | 4 hours |
| `no_idea` | 30 minutes |
| No record | 1 day |

### Acquisition (`acquisition_service.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `BOX_INTERVALS[1]` | 4 hours | Box 1 review interval |
| `BOX_INTERVALS[2]` | 1 day | Box 2 review interval |
| `BOX_INTERVALS[3]` | 3 days | Box 3 review interval |
| `GRADUATION_MIN_REVIEWS` | 5 | Min reviews before graduation (tier 3 standard) |
| `GRADUATION_MIN_ACCURACY` | 0.60 | Min accuracy for graduation (tier 3 standard) |
| `GRADUATION_MIN_CALENDAR_DAYS` | 2 | Reviews must span this many UTC calendar days for distributed confirmation and tier 3 |
| `ELAPSED_GRADUATION_MIN_INTERVAL` | 3 days | Tier E: a correct review (rating ≥ 3) after this much real elapsed time since the last review graduates from any box — long-interval retention is direct consolidation proof (2026-07-08) |
| `ACQUISITION_GRADUATION_POLICY_VERSION` | 2 | Stamped on new acquisition reviews; v2 adds the successful-graduating-review gate and explicit replay evidence |
| `ALIF_DISTRIBUTED_DAY_GRADUATION` | enabled in production | Require a second-day success before early graduation |
| `ROOT_SIBLING_THRESHOLD` | 2 | Known root siblings needed for Easy graduation boost |
| Tier 0: first-correct | times_seen=0 + rating≥3 | Flag off: instant; flag on: Box 2 due next day |
| Practised name (2026-11-18) | `word_category="practiced_name"` + rating≥3, outside the intro-card gap and re-test guard | Graduate at once (`name_correct`), no second-day confirmation |
| Distributed confirmation | ≥2 correct, accuracy≥80%, ≥2 UTC days | Graduate immediately on successful second-day evidence |
| Tier 1: perfect | current rating≥3 + accuracy=100% + seen≥3 | Graduate from any box after distributed-day guard |
| Tier 2: high accuracy | current rating≥3 + accuracy≥80% + seen≥4 + box≥2 | Graduate after distributed-day guard |

### Tashkeel Fading (`sentence_selector.py`, `settings.py`)

| Setting | Default | Purpose |
|---------|---------|---------|
| `tashkeel_mode` | `"always"` | always / fade / never |
| `tashkeel_stability_threshold` | 30.0 days | Stability cutoff for fading in "fade" mode |
| API | `GET/PUT /api/settings/tashkeel` | Read/update settings |

### Cohort (`cohort_service.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `MAX_COHORT_SIZE` | 2000 | Max words in active review pool (raised from 200, 2026-04-11) |

### Leech (`leech_service.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `LEECH_MIN_REVIEWS` | 5 | Minimum total reviews before leech check |
| `LEECH_MAX_ACCURACY` | 0.50 | Accuracy threshold (below = leech) |
| `LEECH_WINDOW_SIZE` | 8 | Sliding window size for recent accuracy |
| `LEECH_MISSES_BEFORE_SUSPENDING_OPEN_MISS` | 3 | An established word with an open miss is suspended only once the run has this many sentence/phrase misses (first miss + two follow-ups) |
| `LEECH_REINTRO_DAILY_CAP` | 8 | Maximum reintroduction episodes admitted per UTC day |
| `LEECH_REINTRO_BOX1_ADMISSION_LIMIT` | 20 (legacy rollback) | Close/limit reintroduction admission at this actionable Box-1 load. Under maintenance, `leech_reintro_box1_admission_limit()` returns `RECOVERY_BOX1_REINTRO_OCCUPANCY_LIMIT` (4) measured against occupancy |
| `RECOVERY_FSRS_MAIN_DUE_LIMIT` | 750 | Shared strict main-lane FSRS recovery/admission threshold |
| Reintro delay (1st) | 3 days | First leech suspension |
| Reintro delay (2nd) | 7 days | Second suspension |
| Reintro delay (3rd+) | 14 days | Third and subsequent suspensions |
| Low-priority leech delay multiplier | 4×, capped at 60 days | Obscure/unranked leeches stay suspended longer before automatic reintro. "Low-priority" = `is_low_priority_lemma()`: a word is **exempt** (full-priority, normal cooldown) when its merged frequency-core `core_rank ≤ MAIN_LANE_MAX_RANK` (5000), regardless of the sparse per-lemma `frequency_rank` (2026-06-22 — previously keyed on `frequency_rank` alone, which throttled 55 genuinely-frequent leeches up to 8 weeks because that field is NULL for ~1/3 of lemmas) |
| Reintro target | Acquisition box 1 | Stats preserved, fresh sentences |

### Topic (`topic_service.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `MAX_TOPIC_BATCH` | 15 | Words per topic cycle |
| `MIN_TOPIC_WORDS` | 5 | Auto-advance when below this |
| Number of domains | 20 | Thematic categories |

### Listening (`listening.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `MIN_REVIEWS_FOR_LISTENING` | 3 | Min reviews before listening eligible |
| `MIN_LISTENING_STABILITY_DAYS` | 7 | Min FSRS stability for listening |
| `MAX_LISTENING_WORDS` | 10 | Max words per listening sentence |

### FSRS

| Parameter | Value | Purpose |
|-----------|-------|---------|
| S₀(Again) | 0.212d | Initial stability for "Again" |
| S₀(Good) | 2.307d | Initial stability for "Good" |
| S₀(Easy) | ~8.3d | Initial stability for "Easy" (root-boost graduation) |
| Stability floor | 1.0d | Below this, "known" → "lapsed" |

### Sentence Pipeline (`update_material.py`, `material_generator.py`, `pipeline_tiers.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `PIPELINE_CAP` | 2000 | Safety valve only — tier lifecycle manages pool |
| `CAP_HEADROOM` | 50 | Step 0 retires to cap minus this |
| `MIN_SENTENCES_PER_WORD` | 3 | Fallback target for JIT/intro (words not yet in tier system) |
| `PREGEN_SENTENCES_PER_CANDIDATE` | 3 | Step C pre-generation for not-yet-introduced words |
| `MAX_RECENCY_EXHAUSTED` | 20 | Warm cache: max recency-exhausted words per run |
| Corpus enrichment default / max | 20 / 50 | Scoped authentic rows prepared per invocation |
| Corpus preflight overfetch / max | 4× / 200 | Cursor-progressive deterministic inventory scan |
| Corpus activation default / max | 0 / 20 | Explicit demand-aware activation; no bulk activation |
| Corpus active ceiling default | 1950 | Activation headroom clamp; override only in a reviewed run |
| Tier 1 boundary | 12h | Due within 12h: target 3, floor 2 |
| Tier 2 boundary | 36h | Due within 36h: target 2, floor 1 |
| Tier 3 boundary | 72h | Due within 72h: target 1, floor 0 |
| Tier 4 | 72h+ | Sentences actively retired, JIT fills when needed |

---

## 19. Divergences: Implementation vs. Research/Intentions

This section tracks where the current implementation deviates from what the research
shows is productive or what the original design documents specified. Each item should
be addressed or explicitly accepted as a conscious trade-off.

### 19.1 ~~Target Accuracy of 85%~~ — RESOLVED

**Research says**: Optimal training accuracy is ~85% (Wilson et al. 2019). Below 70%,
motivation suffers. Above 95%, learning stalls.

**Implemented**: `_intro_slots_for_accuracy()` in `sentence_selector.py` maps recent
2-day accuracy to a graduated auto-introduction rate:

| Accuracy | Slots | Behavior |
|----------|-------|----------|
| <70% | 0 | Pause (struggling) |
| 70-85% | 3 | Slow introduction |
| ≥85% | 5 | Maximum (`MAX_AUTO_INTRO_PER_SESSION`) |

Default: 4 slots when <10 reviews available (conservative for new/returning users).
Accuracy and computed slots are logged in interaction events for analysis.

### 19.2 Session Length Adaptation — Not Implemented

**Research says**: Sessions should be 10-20 items, 10-20 minutes. After 3 consecutive
"Again" ratings, insert 5 easy review items as a "cognitive rest stop." If session
extends beyond 20 minutes, show only review items (no new introductions in overtime).

**Original plan said**: "Track rolling accuracy over the last 10 items during a
session; if it drops below 75%, automatically pause new word introductions."

**Current implementation**: Sessions are built as a fixed batch based on `limit`
parameter. There is no intra-session adaptation. The session is assembled once and
delivered to the frontend — the backend doesn't know if the user is struggling
mid-session.

**Gap**: Sessions are pre-built, not adaptive. The frontend could implement
client-side adaptation but currently does not.

### 19.3 ~~Batch Sentence Generation for Word Sets~~ — RESOLVED

**Implemented**: Multi-target sentence generation via `generate_sentences_multi_target()`
in `llm.py`. Words are grouped into sets of 2-4 (avoiding same-root pairs) via
`group_words_for_multi_target()`. Each generated sentence must contain at least 2 target
words. Validation via `validate_sentence_multi_target()` checks all targets found +
no unknown words.

Used in two paths:
- **On-demand** (`_generate_on_demand()` in `sentence_selector.py`): groups uncovered
  words and tries multi-target first, falls back to single-target. All LLM calls run
  in parallel via `ThreadPoolExecutor(max_workers=8)` — DB storage remains sequential.
  Validation accepts encountered words (passive vocab) so GPT isn't rejected for using
  common words the learner has seen.
- **Cron** (`step_backfill_sentences()` in `update_material.py`): groups words needing
  sentences, multi-target first, single-target for leftovers.

Storage: `Sentence.target_lemma_id` gets the target with fewest existing sentences;
all targets marked via `SentenceWord.is_target_word=True`. Session builder already
discovers coverage via `SentenceWord` join — no schema change needed.

### 19.4 Wrap-Up Quiz + Rapid Re-exposure Re-test (2026-07-25 experiment)

**Research says**: Within-session recall testing strengthens encoding. 3 retrievals
per session is the sweet spot (Nakata 2017). Own-data failure-gap analysis
(2026-07-25, `research/analysis-2026-07-25-rapid-reexposure-proposal.md`): downstream
recall after a failure peaks when re-exposed 10 min–24 h later; <10 min is
massed-practice inflation.

**Current implementation**: `POST /api/review/wrap-up` returns bare-recall cards
(word + transliteration front; gloss/root/wazn/forms/hook back; Got it / Missed →
real review with `review_mode="quiz"`, `sentence_id: null`). It now excludes
function words, proper names, and lemmas with an open exact-surface pilot episode.
Since 2026-10-15 (protocol v3), delivery follows elapsed time:

1. **Interleaved Quick check:** every rating-1 miss queues one pending retry.
   It becomes eligible after four minutes, regardless of intervening card count
   or session boundaries. One check is served at a card boundary or initial load;
   successive checks are separated by at least one minute. Nothing interrupts
   a card after the learner reveals its answer. Failed checks restart the four-minute
   delay. There is no per-session cap or random control arm.
2. **Persistent queue:** AsyncStorage retains pending retries and the last-check
   timestamp across cold starts. A twenty-minute absence keeps retries eligible;
   only entries older than 24 hours expire back to ordinary SRS. Network failures
   keep entries, and successful fetches retain them until answered. Endpoint
   exclusions still apply. Pure timing: `frontend/lib/review/retest.ts`; persistence:
   `frontend/lib/review/retest-store.ts`.
3. **Continuous practice:** the frontend still fetches ten-card batches to keep
   startup fast, but a finished batch automatically consumes the next cached/fresh
   batch. No automatic wrap-up or completion screen. Empty supply stops normally.
   Explicit **Wrap Up** still ends practice and offers the manual quiz/results.
   Rating-2/confused words remain outside this rating-1 retry queue.

**Since 2026-11-20 (protocol v4 and `fragment_retest_v1`).** Yellow misses join the
retry queue (form-only misses and open exact-surface episodes stay out). The newest
eligible miss is served first, and the one-minute spacing is dropped while three or more
are waiting (`RETEST_BACKLOG_NO_SPACING`), because cards with 4–6 due words produce
misses faster than one check per minute. Each miss is assigned by hash to a `fragment`
or `word_card` arm: the fragment arm shows the word in a checked 2–3-word phrase
(`services/word_fragments.py`) when one is ready. Both arms are answered and scheduled
identically (`review_mode="quiz"`); fragments are never session material. A missed
word card regenerates the memory hook. Readout rules: experiment log 2026-11-20.

**Missed-word recovery lane (`missed_word_recovery_v1`, 2026-11-20).** A word-card hit
does not close a miss. An established word's miss (rating 1 or 2 in a sentence) stays
open until it has been correct in sentences twice since (three times after a missed word
card), within 30 days. While open and FSRS-due, the word is scheduled regardless of
focus cohort and frequency lane and competes for a reserved share of base cards;
`generate_due_menu_material` puts open misses at the head of each menu.

**Snap reasons open misses (`lookup_miss_v1`, 2026-11-26).** A reason given on a Snap tap for a word in FSRS review (known/learning/lapsed) writes a `lookup_misses` row with `opens_miss`; `open_misses()` merges these rows with review rows by time and treats each as a rating-1 miss that does not raise `misses_in_run` (so it never counts toward the leech run). It closes like any miss. FSRS state, `ReviewLog` and seen/correct counters are untouched; reasons on acquiring words are evidence only.

**Phrase follow-ups (`fragment_followup_v1`, 2026-11-20).** The retry-card trial was
switched off the day it launched (`RETEST_AB_ACTIVE = False`): every same-day retry is a
word card. Until 2026-11-25 a trial hashed each miss into `phrase` or `sentence`; it was
ended early by learner decision (`FOLLOWUP_AB_ACTIVE = False`, experiment log 2026-11-25)
and every miss now gets phrase follow-ups. A
word that is an open miss, due, with at least two required successes left gets a phrase
card with the session (`followup_fragment_cards`) in place of a reserved sentence card;
the session has one base card fewer per phrase. The phrase is the scheduled review
(`review_mode="fragment"`, rating 3 or 1, ordinary FSRS update). A correct phrase counts
toward closing the miss, but the last required success must be a full sentence; a missed
phrase is a new miss. No phrase in stock means the ordinary sentence card. A miss with a named
mix-up (2026-11-27, `confusion_learning.named_mixups_since`) gets no phrase follow-up and, in the
app, no same-day retry or wrap-up card; the pair practice takes over until a later miss without one.
Each phrase card carries `fragment.missed_at`; the phone keeps when it last answered a phrase for the
word (`lib/review/followup-store.ts`, stored 30 days) and drops a card whose miss is older, so a queue
downloaded before the answer cannot show the phrase again (2026-12-18). One phrase per miss in practice.

**Verb forms in phrases (`verb_phrase_forms_v1`, 2026-11-25, running).** Each verb is
hashed by lemma into `varied` or `standard` (`verb_forms_arm`). Phrases written for a
`varied` verb must include at least two present-tense forms and no repeated person and
number; `standard` verbs keep the ordinary prompt (past tense in practice). Scheduling is
identical in both arms; only the wording of the stocked phrases differs.

| Constant | Value | Location |
|----------|-------|----------|
| `MISSED_RECOVERY_WINDOW_DAYS` | 30 | `missed_word_recovery.py` |
| `MISSED_RECOVERY_REQUIRED_SUCCESSES` | 2 (+1 after a missed word card) | `missed_word_recovery.py` |
| `MISSED_RECOVERY_SLOT_FRACTION` | 0.3 of base cards | `missed_word_recovery.py` |
| `ACQUIRING_RESERVED_SLOT_FRACTION` | 0.4 of base cards | `missed_word_recovery.py` |
| `DUE_MENU_MISSED_PER_MENU` | 40 of 150 | `material_generator.py` |
| `DUE_MENU_MISSED_MIN_FOR_EXTRA_CALL` | 6 | `material_generator.py` |
| `RETEST_BACKLOG_NO_SPACING` | 3 | `frontend/lib/review/retest.ts` |
| `FRAGMENT_MIN_STOCK` | 2 unshown per word | `word_fragments.py` |

**Credit guard** (`RETEST_CREDIT_GAP = 30 min`, `acquisition_service.py`): a quiz-mode
success within the gap of a rating-1 review clears the 5-min retry due-date to the box
interval but cannot promote a box, fast-graduate, or Tier-E/1/2 graduate — the intro
working-memory gate extended to failure re-tests. It is also **counter-neutral**
(conformance v2): neither `times_seen` nor `times_correct` increments, so later
organic reviews see unbiased cumulative accuracy (`total_encounters` + ReviewLog with
`fsrs_log_json.retest_credit_blocked` still record it). Quiz successes are also
excluded from the leech sliding window (`leech_service._recent_accuracy`); quiz
misses count normally everywhere.

### 19.5 ~~Next-Session Recap~~ — REMOVED (2026-02-14)

**Removed**: The recap mechanism was redundant with within-session repetition
(then `MIN_ACQUISITION_EXPOSURES=4`) and bypassed the sentence recency filter, causing
the same sentences to reappear immediately across sessions. The backend endpoint
`POST /api/review/recap` still exists but is no longer called by the frontend.

### 19.6 ~~Forced Day-1 Review~~ — Substantially Addressed

**Research says**: Words need review within 24 hours (after one sleep cycle) for
consolidation. "Forced day-1 review regardless of box position."

**Current implementation** (2026-02-14): Two-phase acquisition:
- Box 1→2 advances within-session (same-day encoding). The selector plans 2
  exposures; any rating-1 failure adds another retry independently.
- Box 2→3 requires `acquisition_next_due` (1-day interval enforced). Forces next-day review.
- Graduation (tier 3) requires reviews on ≥2 UTC calendar days plus `is_due`.
  Tiers 0-2 can graduate on any **successful** review, including collateral
  appearances.

**Remaining gap**: If user doesn't open the app for 2+ days, the review just waits. No push notification. But the interval enforcement ensures words can't skip the day-1 review through rapid in-session advancement.

### 19.7 ~~Root-Aware FSRS Stability Boost~~ — RESOLVED

**Implemented** (2026-02-20): When a word graduates from acquisition, `_graduate()` in
`acquisition_service.py` checks for known root siblings via `_count_known_root_siblings()`.
If 2+ siblings have `knowledge_state="known"`, the word graduates with `Rating.Easy`
(S₀ ≈ 8.3d) instead of the default `Rating.Good` (S₀ ≈ 2.3d) — a ~3.6x
stability boost. The shared 95% scheduler converts that Easy stability into an
initial fuzzed interval around 2–4 days. The initialization decision is stamped in the
graduating acquisition row for version-segmented replay.

Root familiarity still affects word selection (30% weight in learn mode). Now it also
accelerates FSRS scheduling for words with established root families.

| Constant | Value | Location |
|----------|-------|----------|
| `ROOT_SIBLING_THRESHOLD` | 2 | `acquisition_service.py` |

### 19.8 Response Time as Difficulty Signal — Not Used

**Research says**: Slow response on a "correct" answer may indicate fragile knowledge.
Decreasing response time = fluency signal.

**Current implementation**: `response_ms` is captured and stored in ReviewLog and
SentenceReviewLog. It is never used for scheduling decisions.

**Gap**: Data is collected but not utilized. Could inform FSRS difficulty or
acquisition graduation.

### 19.9 A/B Testing Framework — Partially Implemented

**Research says**: N-of-1 between-item experiments are feasible with 80-100 words per
condition, 3-4 weeks duration.

**Original plan said**: "Add `experiment_group` field to ULK, log experiment
assignment in interaction logs."

**Current implementation**: A/B experiment concluded 2026-03-21 with card-first winning
(+28pp first-review accuracy, 2.4x faster graduation). All new acquiring words now get
intro cards. `experiment_intro_cards` in session response — retention-optimized info cards
(pattern, root family, etymology, mnemonic). Single "Continue" button, no self-assessment.
Acknowledgement via `POST /api/review/experiment-intro-ack` sets `experiment_intro_shown_at`
timestamp on ULK, preventing the card from appearing again and enforcing 7-day rescue card cooldown.
**Dynamic cap** (2026-04-07, tightened 2026-04-27, rescoped 2026-04-30): rescue cards use
`min(6, 4 + unintro_backlog // 15)` via `_dynamic_intro_cap()`. First-time intro cards are
uncapped because the hard invariant is stronger: if a non-function word appears in a session
and is still unseen, it must get its card before the sentence. `_with_fallbacks()` now scans
all session words, resolves variant chains to canonical IDs, and promotes cold `new`/`encountered`
session words into acquisition before `_build_intro_cards()` runs. This preserves collateral
credit while avoiding the old "first review before first intro" path. **End-of-session exclusion**
(frontend, 2026-04-27, fixed 2026-04-30): orphan intros may still be deferred out of the final
20%, but sentence-bound intros are never dropped; they are emitted immediately before the first
sentence containing either the card lemma or a variant whose `canonical_lemma_id` matches it.
**Sentence reorder** (frontend, 2026-04-27): intro-bearing sentences are placed in the
front-middle, no-intro sentences fill the wind-down — usually the user finishes practicing,
not facing a fresh-card flood. Replaces fixed `MAX_INTRO_CARDS_PER_SESSION = 5`. Variants
whose canonical lemma is already known or learning skip intro cards entirely (prevents e.g.
بنية intro when بني is known). **Auto-skip at render time**: if the user already answered a
word correctly earlier in the session, its intro card is silently skipped (acknowledged but not shown).

**Session interleaving** (2026-03-30, ordering fix 2026-04-07): Intro cards are distributed
among review sentences: first 2 intro cards, then 1 every 3 sentences. Sentences sharing
words with a recently-shown intro card are placed later in the session to maximize spacing
(greedy maximum-gap algorithm using a `lastSeen` map per intro-card lemma ID). **Critical fix
(2026-04-07)**: unseen intro words previously got `gap = Infinity`, causing sentences to be
placed BEFORE their intro card. Fixed to `gap = -1` so sentences are deferred until after
their intro card is shown. This prevents
the "wall of 25 intro cards" experience after bulk imports while maintaining the same scheduling
and intro card eligibility logic.

**Scoping rules**: Intro cards are built in `_build_intro_cards()` after all sentence selection
and fill phases complete, filtered to canonical non-function lemma IDs that actually appear in
this session. Filters: (1) `times_seen == 0`, (2) `experiment_intro_shown_at IS NULL`,
(3) `total_encounters < 5`. Rescue cards: `times_seen >= 4`, accuracy < 50%, 7-day cooldown,
subject to the dynamic rescue cap.

Analysis: `scripts/analyze_intro_experiment.py` (reviews to graduation, first-review accuracy,
time to graduation).

### 19.10 Sentence Context Quality Labels — Not Implemented

**Research says**: New words need "informative context" (surrounding words help infer
meaning). Mature words need "opaque context" (must recall from memory — a desirable
difficulty).

**Original plan said**: "Tag generated sentences with context informativeness."

**Current implementation**: Sentence generation uses difficulty hints but does not
distinguish between informative and opaque contexts. The difficulty progression
(simple → intermediate) is a proxy but doesn't explicitly target context
informativeness.

**Gap**: Missing a principled approach to context-dependent sentence selection.

### 19.11 ~~Expertise Reversal (Tashkeel Fading)~~ — PARTIALLY RESOLVED

**Implemented** (2026-02-20): Per-word diacritics fading based on FSRS stability.
`LearnerSettings` has `tashkeel_mode` (always/fade/never) and
`tashkeel_stability_threshold` (default 30.0 days). In `sentence_selector.py`,
each word's `show_tashkeel` is computed:
- `mode="always"`: all words show diacritics (default, zero behavior change)
- `mode="fade"`: words with FSRS stability ≥ threshold show without diacritics
- `mode="never"`: no words show diacritics

Frontend (`index.tsx`) conditionally calls `stripDiacritics()` based on `show_tashkeel`.
Settings UI in `more.tsx` with segmented control + threshold display.

**Remaining gap**: Transliteration is still always shown on reveal. No adaptation of
transliteration display to proficiency level.

### 19.12 ~~Leech Detection Threshold~~ — RESOLVED

**Implemented**: Tightened to match the original plan:
- `LEECH_MIN_REVIEWS`: 8 → 5
- `LEECH_MAX_ACCURACY`: 0.40 → 0.50

Leeches now caught after 5 reviews at <50% accuracy (was 8 reviews at <40%).
Matches the "5+ lapses OR <50% accuracy" specification.

### 19.13 Focus Cohort Size — Deferred for Data Analysis

**Research says**: Smaller cohorts (30-50) allow more intensive review per word.

**Original plan said**: Initially 30-50, then adjusted to 25-40 in subsequent
experiments.

**Current implementation**: `MAX_COHORT_SIZE = 2000`. Originally 30-50, expanded to 200
on 2026-02-14, then to 2000 on 2026-04-11 after analysis showed 111 due FSRS words
were silently excluded from sessions. The cap of 200 was causing words to grow
overdue indefinitely without being served.

**Status**: Effectively uncapped at 2000 (well above current due counts of ~300).
Check back on 2026-04-18 whether removing the cohort filter entirely would be safe,
or whether the high cap is sufficient. The greedy set-cover algorithm already handles
prioritization within a session.

### 19.14 credit_type Discrepancy — Documented as Metadata, Originally Planned as Signal

**Original design**: `credit_type` was meant to differentiate how primary vs
collateral words are rated differently.

**Current implementation**: `credit_type` is metadata only. All words in a sentence
get identical treatment based on the user's ternary rating. This is actually correct
per the current research understanding — the user's marking is the signal, not the
scheduling reason.

**Status**: Conscious and correct decision. Not a divergence.

### 19.15 Grammar-Gated Sentence Selection — Minimal Impact

**Research says**: Grammar tier progression should gate which grammar features appear
in sentences.

**Current implementation**: Grammar features affect sentence selection via a 0.8-1.1
multiplier. Sentences with unknown grammar features get a 0.8 penalty but are not
excluded. The impact is marginal compared to the coverage^1.5 and comprehensibility
terms.

**Gap**: Grammar progression exists but has weak scheduling influence.

### 19.16 Pre-Listening Vocabulary Flash — Not Implemented

**Research says**: Pre-listening activities significantly improve comprehension
(Elkhafaifi 2005). Question preview > vocabulary preview > nothing.

**Current implementation**: Listening mode goes straight to audio playback with no
vocabulary pre-flash.

**Gap**: Could improve listening comprehension with a simple UI addition.

### 19.17 Gate Audit Discipline — Lesson Learned (2026-03-19)

**Problem**: The collateral credit change (2026-03-18) altered the word lifecycle — encountered
words now auto-introduce as box-1 acquiring during review. But the comprehensibility gate
still required `stability >= 0.5` for acquiring words, which box-1 doesn't have. Result:
sessions collapsed to 1 card because nearly all sentences failed the gate.

Similarly, variant detection's enclitic fallback bypassed gloss overlap, causing semantically
unrelated words (صيادية "dish" → صياد "hunter") to merge. The mapping verification pipeline
didn't catch this because it operates at sentence_word→lemma level, not lemma→canonical level.

**Principle**: When any algorithm or flow changes word states or how words move between states,
**every gate, filter, and threshold that operates on those states must be audited**. Gates in
the codebase that filter on `knowledge_state`, `stability`, or `canonical_lemma_id`:

| Gate | Location | Filters on |
|------|----------|------------|
| Comprehensibility gate | `sentence_selector.py` (×2: build_session + fill) | knowledge_state, stability |
| Book/corpus acquiring gate | `sentence_selector.py` `_book_sentence_blocked_for_acquiring` (×2: build_session + fill) | source, knowledge_state (due words) |
| Unknown scaffold cap | `sentence_selector.py` | knowledge_state |
| Actionable due-density cap | `sentence_selector.py` (main + fill) | full pre-cohort due set, canonical identity |
| Pipeline backlog gate | `sentence_selector.py` | acquiring count |
| Focus cohort | `cohort_service.py` | knowledge_state |
| Variant resolution | `sentence_selector.py` | canonical_lemma_id |
| Mapping verification | `sentence_validator.py` | lemma_id (not canonical!) |
| Intro card filter | `sentence_selector.py` | times_seen, experiment_group |
| Listening readiness | `sentence_selector.py` | listening_ready set |
| Function word exclusion | `sentence_selector.py` | lemma_ar_bare + function_word_override |
| Mature-collateral exposure classifier | `sentence_review_service.py` | canonical state/card, primary/collateral, mode, rating, due, retrievability |

**Checklist for any lifecycle/state change**:
1. List all gates that reference the affected state field
2. For each gate: does the new flow produce values the gate doesn't expect?
3. For any verification layer: does it operate at the right abstraction level?

---

## Appendix A: Data Flow Diagrams

### A.1 Review Session Lifecycle

```
Frontend                          Backend
   │                                │
   │  GET /review/next-sentences    │
   │ ─────────────────────────────> │
   │                                ├── build_session()
   │                                │   ├── classify words
   │                                │   ├── focus cohort filter
   │                                │   ├── auto-introduce
   │                                │   ├── fetch candidates
   │                                │   ├── score + set cover
   │                                │   ├── acquisition repetition
   │                                │   ├── order (easy bookends)
   │                                │   └── on-demand generation
   │  <───────────────────────────  │
   │  {items, session_id, ...}      │
   │                                │
   │  (user reviews each card)      │
   │                                │
   │  POST /review/submit-sentence  │
   │ ─────────────────────────────> │
   │  {sentence_id,                 ├── submit_sentence_review()
   │   comprehension_signal,        │   ├── per-word rating
   │   missed_lemma_ids,            │   ├── variant→canonical
   │   confused_lemma_ids,          │   ├── acquiring→Leitner
   │   word_review_evidence?}       │   ├── validate/store token evidence
   │                                │   ├── FSRS→submit_review
   │                                │   ├── leech check
   │  <───────────────────────────  │   └── grammar exposure
   │  {word_results}                │
   │                                │
   │  (after all cards done)        │
   │                                │
   │  POST /review/wrap-up          │
   │ ─────────────────────────────> │
   │  {seen_lemma_ids,              ├── Acquiring + missed words
   │   missed_lemma_ids}            │   → word-level recall quiz
   │  <───────────────────────────  │
   │  {cards}                       │
```

### A.2 Word Introduction Pipeline

```
           Learn Mode          Auto-Introduction       OCR/Story Import
               │                      │                       │
               ▼                      ▼                       ▼
        introduce_word()    _auto_introduce_words()    create ULK
               │                      │              (encountered)
               │                      │                       │
               ▼                      ▼                       │
        start_acquisition()   start_acquisition()             │
        (box 1, scheduled)   (box 1, due_immediately)         │
               │                      │                       │
               │                      │        Learn mode / auto-intro
               ▼                      ▼                       │
        generate_material()   generate_material()             │
        (background task)    (background task)                 │
               │                      │                       ▼
               └──────────┬───────────┘              start_acquisition()
                          │
                          ▼
                   ACQUIRING (box 1)
                          │
                   4h → 1d → 3d
                   (5+ reviews, 60%+ accuracy)
                          │
                          ▼
                   FSRS "learning"
                   (S₀ = 2.3 days)
```

---

## Appendix B: Example Scenarios

### B.1 New User — First Session

1. User imports 50 textbook words via OCR → all become `encountered`
2. User opens Learn mode → sees 5 top-frequency candidates (sorted by
   frequency×0.4 + root×0.3 + encountered_bonus×0.5)
3. User introduces 3 words → each enters acquisition box 1 (due in 4h)
4. User opens review → `build_session()` runs:
   - 3 acquiring words (due immediately since `due_immediately=True`)
   - 0 FSRS words (none graduated yet)
   - Auto-intro adds up to 4 from encountered pool (conservative, <10 reviews)
   - Generates on-demand sentences for each acquiring word
   - Session: ~6 planned acquisition cards (3 box-1 acquiring × 2 exposures
     each) plus any auto-intros and any rating-1 retries
5. After 4 hours: words move to box 2 if rated Good (next due: 1 day)

### B.2 Established Learner — Typical Day

1. Open app → `build_session(limit=10)` runs:
   - 5 acquiring words due (boxes 1-3)
   - Cohort has 100 words; 30 FSRS words are due
   - Cohort filter keeps 25 lowest-stability FSRS words + 5 acquiring
   - Auto-intro: accuracy is 82% (70-85% band → 4 slots), acquiring count is 12 (<30), adds up to 4 encountered
   - Greedy set cover selects 10 sentences covering 15 due words
   - Acquisition repetition adds extra cards per per-box target (4 for box-1, 2 for box-2)
   - Session: 18 cards, easy bookend ordering
2. User reviews: understood=12, partial=4, no_idea=2
3. Each sentence → per-word ratings:
   - Understood sentences: all words get rating 3
   - Partial sentences: missed words get 1, confused get 2, rest get 3
   - No_idea sentences: all words get 1
4. Acquiring words checked for graduation (box ≥3, seen ≥5, accuracy ≥60%)
5. Post-review leech check on every rated word (sliding window — a correct review can
   still flip the window into leech territory by evicting an older correct one)

### B.3 Leech Lifecycle

1. Word كَتَبَ has been reviewed 6 times with only 2 correct (33% accuracy)
2. After any subsequent review (any rating): `check_single_word_leech()` fires
3. times_seen=6 ≥ 5 AND accuracy=33% < 50% → **leech detected**
4. Word suspended: `leech_suspended_at` = now, `knowledge_state` = "suspended"
5. After its cooldown, `check_leech_reintroductions()` admits it only when daily and
   recovery-debt capacity are open
6. Word reintroduced: box=1, `acquisition_next_due` = now + 4h, state = "acquiring"
7. Goes through acquisition again with fresh context; leech detection ignores pre-episode
   failures until five new reviews exist
8. If it leeches again 3+ times → should be flagged for manual review (not yet
   implemented)

---

## Appendix C: Maintaining This Document

When making changes to the scheduling system, update this document:

1. **New constants**: Add to Section 18
2. **Algorithm changes**: Update the relevant section's description and diagrams
3. **New divergences discovered**: Add to Section 19
4. **Divergences resolved**: Move from Section 19 to a "Resolved" subsection or remove
5. **New entry points**: Add to Section 3
6. **New review modes**: Add a new section

Also update:
- `CLAUDE.md` for architectural changes
- `research/experiment-log.md` for algorithm changes
- `IDEAS.md` for new ideas discovered during implementation

<a id="reading-attention-v1--2026-09-19"></a>

## Novel sprint v1 — 2026-10-04

**Goal.** Finish one real novel (*رجال في الشمس*) by 31 December 2026 with a weekly
recall/speed test. Protocol: `research/novel-sprint-2026-10/README.md`; decision record:
experiment-log `2026-10-04 "Novel sprint v1"`.

**Switch.** `ALIF_NOVEL_SPRINT=1` (default off; `learning_policy.novel_sprint_enabled()`).
Active only while `low_energy_maintenance_v1` is also active, so every maintenance card
rule stays in force and switching the sprint off restores the maintenance policy exactly.
Policy version reported in `selection_diagnostics.learning_policy_version` becomes
`novel_sprint_v1`. Constants are read at process start (restart after toggling).

**What changes (intake only).**

| Setting | Maintenance | Novel sprint |
|---|---|---|
| True-new cap per UTC day (`DAILY_INTRO_CAP`) | 2 | 8 |
| Recovery ladder: primary reading cards for any intro / full budget | 40 / 100 | 20 / 60 |
| Recovery budgets 0 / mid / full | 0 / 1 / 2 | 0 / 4 / 8 |
| Accuracy floors (pause / mid / full) | <80% / 80–85% / ≥85% | unchanged |
| Recovery triggers (Box-1 ≥5, Box-2 due ≥30, strict main due ≥750) | unchanged | unchanged |

**Reading targets (`reading_targets`, model `ReadingTarget`).** Explicit per-text intent,
separate from memory state and from attention: `(lemma_id, program)` unique, `chapter`,
`text_count` (token frequency in the target text), `retired_at`. Staged by
`scripts/novel_sprint_feed.py` through `reading_readiness.analyze()` (the hardened
text→lemma path). Effects:

- `word_selector.select_next_words`: an open target is the top priority tier
  (`_TIER_READING_TARGET` 300 + 0.5 × min(text_count, 20) − 0.1 × (chapter − 1)), above reading recurrence (260);
  `score_breakdown.priority_tier == "reading_target"`. Tier applies whenever a target is
  open, independent of the env switch (a target is explicit learner intent).
- `automatic_attention.attention_plan`: a targeted word is `maintain` with reason
  `reading_attention_v1:reading_target`, evaluated before recurrence/frequency, so rare
  book words are not staged as `reading_support` and blocked at `is_maintained`. A
  targeted lemma with no knowledge row receives an `encountered` staging row. Retiring
  the target returns the word to the ordinary rules.
- Nothing else: a target never creates a card, never bypasses `start_acquisition()` or its
  budget, never changes `UserLemmaKnowledge.source`, and is inert once the word is acquiring
  or beyond.

**Gate audit (Rule 8).** Comprehensibility gates, unknown-scaffold cap, pipeline backlog
gate, focus cohort, variant resolution (targets resolve to canonical before staging), intro
card filter (`gates_completed_at` still required), listening readiness, function-word
exclusion: unchanged. The only new interaction is the attention plan order above.

**Guardrails carried over.** Old-word ≥7-day clean rate <80% or ≥14-day <78% is a warning;
strict main FSRS due ≥1,000 after the first week is a stop. The maintenance stop rule
"more than two true-new acquisitions in one UTC day" is retired for the sprint.

## Pre-read v1 — 2026-11-15

The learner photographs the next 10–20 pages of a book they are about to read
(`app/preread.tsx`, `/api/preread`). Everything after the photos is automatic; there is
no picking step.

- **Learn.** Unknown words on the pages (`new`/`encountered`/no row, glossed, not names)
  are scored `1.5·importance + 1.5·log2(1+count_here) + frequency_bonus(rank)`
  (`preread_service.learn_score`). `importance` 0–3 comes from one Sonnet call that reads
  all the pages with the candidate list ("how much does a reader lose without this
  word"); 0 also catches wrong-sense matches (same spelling, different word) and drops
  the word. The top `6 × pages` (min 15, max 90) with score ≥ 3.0 enter acquisition at
  once as learner picks (`source="preread"`, in `LEARNER_PICK_SOURCES`): Box 1, due now,
  outside the daily/recovery budget, the same path as a Snap Add.
- **Refresh.** Words in FSRS that occur in the pages and are likely forgotten
  (`known` with retrievability < 0.90, or `learning`/`lapsed`), still maintained, rated
  importance ≥ 1: up to `4 × pages` (max 60) get their FSRS `due` set to now, once
  (`pull_forward`). No card is created or restarted; the next review is simply early,
  and FSRS credits it as an early review. Words already due are left alone.
- **Session priority (v1.1, same day).** Under recovery most shaky words are already
  overdue, so moving `due` alone changed nothing (live run: 24/24 already due). For
  `PRIORITY_DAYS` (4) after a batch finishes, `preread_service.active_priority_ids()`
  (entered learn words + shaky words) feeds `build_session`: due words in that set are
  scheduled even if their frequency lane is slow, and every candidate sentence covering
  one gets `PREREAD_BOOST` ×3 at all three scoring sites (initial greedy cover and both
  re-scoring loops). The oldest-due opening block (`OLDEST_DUE_FIRST_BLOCK`) is unchanged.
  Since 2026-11-18 entered words and names that have not had a first card (`acquiring`,
  `times_seen` 0) stay in the set for `UNSEEN_PRIORITY_DAYS` (21); the rest leave after 4.
- **Paired sentences (2026-11-18).** After the single-target batches,
  `generate_paired_material()` generates sentences that each practise two of the batch's
  acquiring words (multi-target path, at most 20 pairs, names excluded), so one card can
  review two new words.
- **Due-word menu sentences (2026-11-18).** `generate_due_menu_material()` (warm cache
  phase 3f) keeps a stock of `DUE_MENU_STOCK_TARGET` (60) unshown `llm` sentences that each
  carry at least `DUE_MENU_MIN_PRIORITY` (4) FSRS-due words. When the stock is short it makes
  up to `DUE_MENU_MAX_CALLS` (2) calls per warm run; each call offers `DUE_MENU_SIZE` (150)
  due words not yet in the stock (main lane first, then slow lane) plus
  `DUE_MENU_SUPPORT_SIZE` (200) not-due known words, and asks for
  `DUE_MENU_SENTENCES_PER_CALL` (12) sentences of 9–13 words with 4 to
  `MAX_DUE_WORDS_PER_SENTENCE_CARD` priority words each. A sentence is stored only if every
  word is known, it passes the quality gate and mapping verification, and it carries at
  least `DUE_MENU_DENSE_MIN` (3) due words and no more due words than the card cap. The
  primary target is the due word with the fewest reviewable sentences; only that word is
  required to survive verification. Nothing in session building changed: `due_coverage ^ 1.5`
  already prefers these sentences. Acquiring words are never on the menu.
- **Everyday vocabulary targets (2026-11-18).** `scripts/stage_everyday_words.py` stages a
  curated checklist of concrete words (colours, trades, people, physical adjectives,
  household objects, animals) as `reading_targets` with program `everyday_core`. They enter
  through ordinary capped intake at the reading-target tier, after learner picks.
- **Names (practised since 2026-11-15, learner decision).** Proper names on the pages
  are listed, glossed and transliterated, and up to `NAMES_MAX` (30) are practised
  (`preread_service.practice_names`): a stored `proper_name` lemma is moved to
  `word_category="practiced_name"`, a name with no lemma is created in that category,
  and each enters acquisition as a learner pick like a learn word (gates, sentences,
  four-day priority). A name whose spelling resolves to an ordinary word is skipped, so
  a real word is never relabelled. `practiced_name` is not in the inert set: every
  name filter keys on `word_category == "proper_name"`, so selection, credit and scaffold
  counts treat a practised name as a normal word, except graduation: one correct answer
  graduates it (2026-11-18). All other names stay inert.
- **Sense check (2026-11-16).** After selection, every learn or shaky word matched to an
  existing lemma goes through one Sonnet pass (`preread_service.check_senses`) that
  compares the stored gloss with how the pages use the word. `broader` (same word, gloss
  lacks this sense, e.g. قَرْن "horn" where the pages mean "century") widens the gloss to
  a general one with the page's sense first ("century; horn"); since 2026-11-26 it is
  written only when the gloss gate approves it (`services/gloss_gate.py`), compare-and-set
  on the old gloss (`preread_service.regloss`), and memory hooks are kept. `different` (a homograph
  or another verb form, e.g. عَمَدَ "to set about" matched to عَمَّدَ "to baptize")
  replaces the word's identity with the page's lexeme so `_create_and_introduce`'s sense
  gate re-routes to a sibling or creates it; a shaky word of that kind moves to the
  learn list and is not pulled forward. A failed check keeps the stored glosses. Events:
  `preread_regloss`, `preread_sense_reroute`. Prompted by batch 1, where four refreshed
  words carried a different stored sense and two words were the wrong lexeme.
- Each page is also saved as a `SnapPage`, so its full translation opens in Snap.
- After the plan is applied, new lemmas run `run_quality_gates()`, then every pre-read
  word with fewer than `MIN_SENTENCES_PER_WORD` reviewable sentences gets
  `batch_generate_material` in batches of 10.

**Gate audit (Rule 8).** Same as Learner picks v1 below: a batch puts up to ~60 words in
Box 1 at once, which trips the Box-1 recovery trigger and closes leech reintroduction
until they move on, and lowers sentence comprehensibility while they are unknown
scaffold. Accepted by the learner ("very aggressive; I am reading these pages in the
next two days"). Pulled-forward FSRS words add to the main-lane due count for that day.
The ×3 boost and the slow-lane override apply only to due words and only for four days;
they change ordering within a session, not session size or any due date.

## Learner picks v1 — 2026-11-15

Words the learner explicitly brings in are learned now, even under recovery.
`attention_policy.LEARNER_PICK_SOURCES = {"snap", "textbook_scan", "preread"}`: a Snap word the
learner taps Add on (`/api/discover/add` with `source="snap"`), every word of a
scanned textbook page, and the words a pre-read batch selects (see "Pre-read v1").

- `start_acquisition(..., learner_pick=True)` skips the daily and recovery budgets
  (like `leech_reintro`) and import staging. Only the pick actions pass the flag
  (`_record_textbook_encounter`; `/api/discover/add` via `introduce_word` when
  `source="snap"`). Other promotion paths that pass a stored `textbook_scan`/`snap`
  source (session build) keep the budget. A pick still counts as true-new intake, so it
  consumes the budget other sources would get that day.
- `admit_learner_pick()` lets a pick override automatic `reading_support` staging only
  while the word is `new`/`encountered`/`acquiring`. It never resumes identity-QA
  `parked` rows and never changes a word with review history.
- `textbook_scan` is no longer in `STAGED_SOURCES`.
- `automatic_attention.attention_plan`: a pick in `new`/`encountered`/`acquiring` is
  `maintain` with reason `automatic_attention_v2:learner_pick`, evaluated right after
  reading targets. After acquisition the ordinary cost/frequency rules apply.
- `word_selector.select_next_words`: `_TIER_LEARNER_PICK` 320, above the reading-target
  maximum. It ranks encountered picks that predate v1 (old scans, cap-deferred Snap
  adds) first in the ordinary earned budget. They are not bulk-promoted.

**Gate audit (Rule 8).** Comprehensibility gate and unknown-scaffold cap: picks are
acquiring Box-1 words, which already count as unknown scaffold, so a large scan makes
fewer sentences comprehensible until they mature (accepted). Box-1 recovery trigger
(≥5) and leech-reintro admission (occupancy ≥4): reached sooner while picks are in
Box 1 (accepted cost of the "no limit" choice). Focus cohort, variant resolution
(scan resolves canonical first; post-gate variants still reset to encountered),
intro-card filter (`gates_completed_at` still required, so an ungated pick waits for
its gates), listening readiness, function-word and proper-name exclusion: unchanged.

## Automatic reading attention v2 — 2026-09-19

This section supersedes the brief manual v1 release at the learner’s explicit request.

Attention eligibility is independent of `knowledge_state` and import provenance.
`UserLemmaKnowledge.attention_disposition` is `maintain` (legacy default),
`reading_support`, or `parked`. Both non-maintenance values exclude canonical
words and their variant chains from due counts, recovery debt, cohorts, leech
reintroduction, intake, generation targets and scaffold. Memory cards, review
history, state and counts remain intact when the disposition changes. Dictionary
and supported-reading access remain available. Current knowledge totals include
parked words; current debt counts exclude them.

**Versioned scheduling exception:** stale/offline sentence reviews preserve
exact-token `WordReviewEvidence` and increment encounters, but do not create
scheduled `ReviewLog` rows or update memory for non-maintained words, including
red/yellow outcomes. Sentence receipts retain retry idempotency. Low-level FSRS
and acquisition endpoints resolve canonical identity and cannot restart them.
This adds an explicit exception alongside mature-collateral exposure v1.

New external/book/textbook vocabulary is staged for automatic evaluation. The
learner never classifies individual words. `automatic_attention.refresh_attention`
runs before each fresh non-prefetch session and before normal material maintenance
(3-hourly cron); the standalone script previews by default and applies with
`--apply`. It changes only attention fields and stages a validated encountered row
when repeated authentic reading makes a previously untouched word relevant.

Rules, in order: preserve identity-QA parking; ignore variants, inert/function
words and ungated identities; maintain a word occurring in at least two distinct
recent authentic reading contexts (30 days); maintain broad frequency <=5,000
(best positive lemma/CAMeL/news/Buckwalter/arTenTen/KELLY rank, excluding the fused
and Quran ranks); stage other unintroduced words; protect established words with
positive Hindawi evidence <=5,000; protect missing-rank uncertainty; move remaining
lower-priority words with >=6 recent scheduled judgments and >=3 failures among
the latest 8 into reading support; retain inexpensive established words. The cost
window does not decay with the wall clock, so quiet time alone cannot re-enroll a
costly word. New reading relevance can restore it without resetting its card.

Authentic contexts come from QA-verified book/corpus sentences actually reviewed,
completed book-reader ranges (distinct sentence indices), or uniquely exact-matched
supported-chapter word lookups (distinct paragraphs). Generated practice/import
inventory never counts as reading relevance. Ambiguous lookups stay unresolved.
The recurrence priority is 260 points while the 30-day evidence remains; mixed
Quran/fused core rank remains audit metadata, and general intake bonuses now use
the broad frequency evidence. Automatic eligibility is not automatic acquisition:
the same recovery-aware 0–2/day cap applies. Legacy attention PUT returns 410;
legacy book opt-ins cannot override the automatic result.
Bookifier and Dragoman now use the same frequency lanes as other artifacts.

Ordinary review sentences containing non-maintained tokens are excluded through
`reviewable_sentence_clauses`; this does not delete or deactivate stored text.
Fresh generation omits those words from its prompt pool. Eligible scaffold is
sampled uniformly, without inverse inventory-count or lapse-risk pressure; this
removes a demonstrated rarity amplifier without interpreting NULL/>5k as useless.
A rank-based scaffold rejection cap remains unactivated.

Gate audit (§19.17):

| Gate / route | v2 behavior |
|---|---|
| Main/fill comprehensibility, unknown scaffold, book/corpus and due density | Shared sentence eligibility removes opted-out tokens before existing checks |
| Pipeline backlog, recovery, due stats, cohort and listening | Shared canonical maintenance predicate filters operational rows |
| Variant resolution and intro/reintro | Variant chains inherit canonical exclusion; automatic intake honors cap |
| Generated single/multi-target supply, warm cache, deficit refill | Excluded targets/scaffold omitted; no alternate generation path |
| Sentence and direct reviews, leech recovery | No scheduled credit/resurrection; token ledger and receipts retained |
| Book Next and story completion | New vocabulary stages; completed ranges inform later automatic selection; QA parked words remain inert |
| OCR and external imports | New support rows; existing commitments preserved |
| Speculative prefetch | No disposition writes, promotions or intake-budget use |
| Inert/function words and mapping verification | Existing classification, identity and QA gates unchanged |

The supported-reading shortcut is available during review; finishing the card
queue is not a prerequisite. Try a few reviews then a short passage within the
same visit. Evaluate passage completion, help and effort separately from due
counts. See the rollout record in `research/reading-attention-2026-09-19/`.
