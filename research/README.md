# Alif — Research Index

## Fluency, syntax, morphosyntax, and non-fungible study slots — December 6, 2026

[Strategic review & slot-native plan](analysis-2026-12-06-fluency-syntax-and-slots.md):
reconciled through Dec 6 live-prod state (161 words known in 14d, firm words 1,978→1,912, Macron 40→27 unknowns/page with 294/373 1-page long tail, realistic coverage timeline ~87–88% Feb 1 / 95% Apr 2027 / 98% Aug 2027), Alif-vs-*Momo* syntax chasm (8w vs 17–61w; 3–8× fewer subordinators, negation, discourse connectors, relatives), non-transparent verb+preposition & discourse skeleton chunks, and non-fungible time-slot plan. Expanded [listening-phonology-2026-12/](listening-phonology-2026-12/README.md) (`https://arabic-sound-joins.pages.dev`) with 4 morphosyntax/chunk sections, 44 forced-parsing Ear & Eye drills, 6 multi-clause unfolding passages, and a 40-item Fast Eyes unvocalized chunk flush, plus [rwl-studio-2026-12/](rwl-studio-2026-12/README.md) (`https://arabic-sound-joins.pages.dev/rwl/`) for synced Reading-While-Listening with exact `edge-tts` `WordBoundary` highlighting (`Zariyah` + `Hamed`).

## Outside-view reassessment & Zone-2 listening bridge — November 29, 2026

[Reassessment & Macron audio experiments](analysis-2026-11-29-outside-view-and-listening-bridge.md):
10-month live-DB audit corrected for off-app reading/TV/quiet-setting constraints, live `edge-tts`
voice & `WordBoundary` benchmark on Macron Page #24, ear-test readout of four hands-free listening
formats (Zone-4 snowball/interlinear strain vs. Zone-2 two-host Book Club comfort), and live
15.9-minute Pilot Episode 1 on `/api/podcasts/feed.xml`. Decision: experiment-log
`2026-11-29 (2) "Outside-view reassessment, Zone-2 Macron Book Club audio pilot, and tab bar cleanup"`.

## Snap page pre-match — November 26, 2026

[Measurement](snap-prematch-2026-11/README.md): one background pass per snapped page gives the same
final word as the per-tap sense check on 30 of 34 logged checks (the other 4 acceptable), covers
all 62 logged taps, and flags 14–20 % of matched surfaces as another word or too narrow a gloss.
The check must be per surface, not per entry. Decision: experiment-log `2026-11-26 "Snap page pre-match"`.

## Reading automaticity — November 3, 2026

[Audit and clean reading timing](automaticity-2026-11-03/README.md): September–November
engagement, primary retention by scheduling gap, the clean no-help sentence proxy (37/75
last week), and 39 observed confusion components (بالغ/بلغ, هدف/هتف, استقبال/مستقبل/استقبل).
Timing and the docked word help shipped 2026-11-21; red-word capture is deferred. Decision:
experiment-log `2026-11-21 "Clean sentence reading timing"`.

## Novel sprint — October 4, 2026

[Finish *Men in the Sun* by 31 December](novel-sprint-2026-10/README.md): the goal, the weekly
L1 oral-recall + speed test, reading targets as the intake mechanism, success and stop rules.
Supporting: [recall-protocol research](novel-sprint-2026-10/recall-protocol-research.md) (Bernhardt
recall, prompting without leaking, intrusion coding, Arabic wpm norms, LLM scoring limits) and
[Petrarca voice-assessment audit](novel-sprint-2026-10/petrarca-voice-audit.md) (reusable
transcription/scoring pipeline). Decision: experiment-log `2026-10-04 "Novel sprint v1"`.

## Reading attention v1 — implementation

[Implementation, validation and rollout](reading-attention-2026-09-19/README.md): reversible maintenance choices, staged imports, bounded reading intake, simpler scaffold sampling and exact identity exclusions.

## Vocabulary and attention investigation — September 19, 2026

[Vocabulary coverage against real books](analysis-2026-11-25-vocabulary-coverage.md): token-level coverage of books, Wikipedia and the learner's own pages (about 81%), why headword matching and the fused frequency core mislead, the due backlog and firm base by book rank, the participle grouping inconsistency. Basis for `book_frequency_v1`.

[Which entry gets the credit](analysis-2026-11-25-word-credit.md): token by token, the entry Alif credits against the dictionary lemma. 810 common words had no entry (فكرة was credited to كرة "ball", verbal nouns and participles to their verbs); how the fold happens, what was created on 2026-11-25 and what is still open. Evidence in `word-credit-2026-11-25/`.

[Can Alif measure per-word reading speed?](analysis-2026-11-25-reading-speed.md): not from sentence timings (one clock for nine words; reliability 0.27 at five sentences). What is measurable now, a usable definition for later, and the capture changes that would make it work. Evidence in `reading-speed-2026-11-25/`.

[Sentence review check, 25 November](analysis-2026-11-25-sentence-review-check.md): one week after the missed-word lane and dense cards: red misses return in 19 hours instead of two weeks, recall on due words is lower (mostly backlog, partly unexplained), interim numbers for the phrase follow-up trial, what the reading timing and cause marks are used for, and three proposed trials.

[Missed words after the denser cards](analysis-2026-11-20-missed-word-recovery.md): first review-side reading after the 18–19 Nov generation changes (due words per card 2.4 → 4.05 at the same time per card), the two-week wait before a missed established word returns, word cards falling behind dense cards, and acquiring words crowded out. Led to the 2026-11-20 experiment-log entry (missed-word lane, acquiring reserve, fragment retry A/B).

[Which models run, and a test of newer ones](analysis-2026-11-18-model-check.md): the models behind each job, a three-way sentence-writer comparison on the production dense-sentence path (GPT-6.1 Sol stored 55 of 96, Sonnet 39, Opus 40), a four-model page-scan comparison (current model kept), and the fallback-pin update. Follow-up 2026-11-19: most sentences lost at the mapping check were caused by wrong part-of-speech labels on entries, not missing words; 448 labels corrected, stored dense sentences up from 31 to 41 of 48 (GPT) and 25 to 36 (Sonnet); dense sentences moved to GPT-6.1 Sol.

[Which words fill a review sentence](analysis-2026-11-18-sentence-diversity.md): lifetime and recent exposure per word, the share of sentence slots that do scheduled work (a third), basic words missing from the vocabulary, and a read-only generation experiment in which a menu of due words raised due words per sentence from 2.3 to 4–5. Recommendation only; nothing activated.

[Engagement and tuning check](analysis-2026-11-18-engagement-and-tuning.md): activity from February to November, FSRS calibration (well calibrated; reviews are late), the 911-word overdue backlog, new-word throughput per card, and the finding that automatic introduction had stopped because the phone builds only prefetched sessions. Led to the 2026-11-18 experiment-log entry.

[Vocabulary selection should buy reading progress](analysis-2026-09-19-vocabulary-attention.md): fresh production audit, rare scaffold exposure, textbook-tier dominance, reproduced Quran/core identity errors, source-based slow-lane omissions, deployment drift, and a proposal for bounded maintenance around modern-fiction reading. Includes reproducible scripts and a per-word audit; no production changes.

## Open spec — September 18, 2026

[Hermetic tests, coherent review sentences, and next steps](spec-2026-09-18-test-isolation-sentence-quality.md): the fast suite made 396 real provider calls; 45% of sampled review sentences were forced or word salad, tracking rare-word density; ordered plan after maintenance v1.1/v1.1b. Evidence in [spec-2026-09-18/](spec-2026-09-18/).

## Current reading checkpoint — September 15, 2026

[Updated analytics and reading process](analysis-2026-09-15-reading-refresh.md): fresh production snapshot, maintenance guardrails, matched older-word checks, and [three prepared restart portions](reading-refresh-2026-09-15/reading-next.md).

## Algorithm Redesign (2026-02-12) — START HERE

After OCR import of ~100 textbook pages caused accuracy to crash from 78% to 25%, a comprehensive research effort was conducted to redesign the learning algorithm. **Read these files in this order:**

| # | File | What It Contains |
|---|------|-----------------|
| 1 | [learner-profile-2026-02-12.md](learner-profile-2026-02-12.md) | **User interview**: goals, motivations, learning style, trust breakers, constraints. The "why" behind all design decisions. |
| 2 | [learning-algorithm-redesign-2026-02-12.md](learning-algorithm-redesign-2026-02-12.md) | **Original plan**: production data diagnosis, initial literature review, proposed algorithm changes (8 sections), implementation phases (7 phases), deep research questions. |
| 3 | [deep-research-compilation-2026-02-12.md](deep-research-compilation-2026-02-12.md) | **Deep research compilation** (8 parallel agents): FSRS-6 internals, cognitive science, Arabic-specific learning, session design, sentence-centric SRS, leech management, N-of-1 experimental design, codebase change points. Includes synthesized algorithm proposal and master reference list. |
| 4 | [experiment-log.md](experiment-log.md) | **Running experiment log**: entry for 2026-02-12 has root cause analysis, hypotheses H13-H16, and deep research summary. |

### Key Decisions Already Made (from user interview)
- **Sentences always** — never isolated word flashcards
- **Full automation** — algorithm decides everything, user just engages honestly
- **Reading focus only** — listening is deferred
- **North star metric**: genuinely known words growing week over week (not FSRS-inflated)
- **Motivational engine**: Story import → targeted practice → fluent reading ("the magic moment")
- **Variable sessions**: 3-30 cards, must front-load highest-impact items

### Proposed Three-Phase Word Lifecycle
```
ENCOUNTERED → ACQUIRING (Leitner 3-box: 4h→1d→3d) → FSRS-6 scheduling
```

### Top Research Findings Informing Design
1. FSRS has no native acquisition phase — all commercial apps add one
2. 8-12 meaningful encounters needed for stable vocabulary
3. Sleep consolidation mandatory — first review must be next day
4. Semantic clustering (root siblings together) IMPEDES learning
5. 85% session accuracy optimizes both learning and motivation
6. 3 within-session retrievals is the sweet spot
7. Self-assessment unreliable — word-tapping is the critical corrective
8. Failed retrieval ("no_idea") has genuine learning value

---

## Cross-Project Learning Science Research

| File | Contents |
|------|----------|
| [~/src/research/notes/alif-vocabulary-coverage-research.md](../../research/notes/alif-vocabulary-coverage-research.md) | **Vocabulary coverage thresholds and pre-loading deep dive** (March 2026): Laufer 1989, Hu & Nation 2000, Nation 2006, Schmitt et al. 2011, Kremmel et al. 2023 replication, Boudelaa & Marslen-Wilson 2013 (Arabic psycholinguistics). Key finding: the 98% figure was **extrapolated via regression** (n=66), not directly tested; Schmitt et al. (n=661) found a linear relationship with no threshold. Three distinct thresholds (95% = minimal comprehension, 98% = incidental acquisition). Type vs. token distinction: sort pre-loading queue by **token frequency within the specific target text**. Arabic root-family partial credit model: L2 learners rely on roots 87.5% of time; ~50-70% partial access to warm unknowns. 7 concrete recommendations: Reading Readiness score, cold-unknown-first pre-loading, 7-10 items per session, don't chase 100%. |
| [~/src/research/notes/bjork-desirable-difficulties-srs-research.md](../../research/notes/bjork-desirable-difficulties-srs-research.md) | **Bjork Desirable Difficulties deep dive** (March 2026): Read actual papers — Bjork & Bjork (2020), (2014), "Forgetting as a Friend", Karpicke & Roediger 2008 *Science*, Richland et al. 2009 pretesting paper. Storage vs. retrieval strength mechanics. Critical finding: Wozniak's empirical data puts peak acquisition at **80% retention (20% forgetting)**, not 90% — FSRS default may be too conservative. Pretesting effect d=1.1, testing effect d=4.03 (dropping items reduces 1-week retention 80%→33%), interleaving 63% vs 20%. 10 specific Alif improvements: two-tier retention target, formal pretesting before Story/Goal Mode, root-interleaving within sessions, warm-up formalization, progressive tashkeel fading, collateral credit guard. |
| [~/src/research/notes/atomic-deep-analogue-digital-research.md](../../research/notes/atomic-deep-analogue-digital-research.md) | **Atomic↔Deep / Analogue↔Digital framework** (March 2026): Comprehensive literature review on the micro/deep cycle from the Alif blog post. Covers Bjork desirable difficulties + New Theory of Disuse (storage vs. retrieval strength), Schmidt Noticing Hypothesis (priming mechanism for pre-study), Laufer & Hulstijn Involvement Load Hypothesis (depth of processing per learning event), Nation's 98% vocabulary coverage threshold, Pellicer-Sánchez 2021 pre-reading vocabulary instruction, tools landscape (jpdb.io pre-loading, Refold/AJATT methodology, LingQ/Migaku sentence mining). Includes "Implications for Alif" sections growing as 5 deep-dive subagents complete research. **Read this for SLA foundations of Alif's prestudy and reading-session design.** |

---

## Earlier Research (2026-02-08)

Initial technology research conducted before app development.

| File | Contents |
|------|----------|
| [arabic-morphology-tools.md](arabic-morphology-tools.md) | Root extraction, lemmatization, conjugation, stemming libraries |
| [arabic-datasets-corpora.md](arabic-datasets-corpora.md) | Word frequency lists, dictionaries, root databases, treebanks, corpora |
| [arabic-apis-services.md](arabic-apis-services.md) | Free APIs for morphology, diacritization, TTS, translation, NLP |
| [arabic-diacritization.md](arabic-diacritization.md) | Tashkeel tools, deep learning models, accuracy benchmarks |
| [arabic-learning-architecture.md](arabic-learning-architecture.md) | Architecture patterns, data models, LLM+tools pipeline, roadmap |

## Corpus & Sentence Research

| File | Contents |
|------|----------|
| [corpus-vs-llm-feasibility-2026-02-21.md](corpus-vs-llm-feasibility-2026-02-21.md) | **Feasibility analysis**: corpus selection vs LLM generation. Architecture, cost projections, vocabulary growth hit rates, phased implementation plan. The strategic decision doc. |
| [arabic-sentence-corpora-2026-02-21.md](arabic-sentence-corpora-2026-02-21.md) | Survey of 17 Arabic corpora for sentence mining: sizes, licenses, diacritics, translations, integration recommendations |

## Typography & Reading

| File | Contents |
|------|----------|
| [arabic-ligatures-reference.html](arabic-ligatures-reference.html) | Interactive reference: all 28 letter forms, mandatory/special ligatures, font comparison (Amiri/Scheherazade/Noto), tricky letter pairs with IPA, live font preview |

## Analysis Reports

| File | Contents |
|------|----------|
| [analysis-2026-09-18-sentence-rarity.md](analysis-2026-09-18-sentence-rarity.md) + [code and results](sentence-rarity-2026-09-18/) | **Where rare words in review sentences come from.** A wrong `_CAMEL_CACHE` path left 1,700 lemmas unranked since March, so common words read as rare. After repair 10.3% of the pool is rare; the inverse-count prompt sampler raises that to 22%. Rare scaffold went from 2.7% in June to 17% in July (Bookifier imports) and 22% in September. Revised B1/B2 plan. |
| [analysis-2026-09-06-reading-followup.md](analysis-2026-09-06-reading-followup.md) | **Reading follow-up (2026-09-06).** [Reading follow-up](analysis-2026-09-06-reading-followup.md): story reread 86→53 seconds and puzzle-solving→flowing; no explanation openings recorded; familiar-phrase vowel medians similar; here/there later reported effortful; woman/man confirmed as a misclick. |
| [analysis-2026-09-06-reading-assessment.md](analysis-2026-09-06-reading-assessment.md) | **Direct reading assessment (2026-09-06).** [Arabic reading assessment results](analysis-2026-09-06-reading-assessment.md): 6/6 passage questions, 22/24 word meanings, 8/8 supplied-vocabulary sentence meanings; accurate but effortful reading, exploratory form-access signal, and explicit test-design limitations. |
| [reading-followup-2026-09-06/reading-session-01.md](reading-followup-2026-09-06/reading-session-01.md) | **Prepared Momo reading session (2026-09-06).** [Momo: stories with wings](reading-followup-2026-09-06/reading-session-01.md), a short vowel-supported excerpt for beginning the reading bridge; no completion claimed. |
| [analysis-2026-09-05-reading-fluency-reassessment.md](analysis-2026-09-05-reading-fluency-reassessment.md) | **Strategic reading-fluency reassessment (2026-09-05).** [Reading fluency, motivation, and the transition from review to real texts](analysis-2026-09-05-reading-fluency-reassessment.md). Fresh read-only September backup analysis, conversation synthesis, literature checks, and a proposed supported-reading trial. Incorporates the learner's clarification that energy depends partly on the app experience. The September 3 maintenance policy is the baseline; no new learning policy is implemented by this report. |
| [low-energy-maintenance-experiment-2026-09-03.md](low-energy-maintenance-experiment-2026-09-03.md) | **Preregistered 60-day maintenance experiment for a sustainable ~30-card routine.** Freezes the baseline and the bundled policy: ≤4 actionable due words/card, mature high-R collateral as exposure-only, history-risk ordering, one workload-neutral confusion-context rescue, no automatic passage cards, and 0/1/2 recovery intake. Defines day 3/7/14/30/60 checks, success criteria, stop/warn signals, rollback, and the lifecycle gate audit. |
| [analysis-2026-08-09-recovery-and-story-efficiency.md](analysis-2026-08-09-recovery-and-story-efficiency.md) | **Post-vacation recovery and embedded-story readout.** Uses red/yellow word judgments rather than length-confounded whole-card comprehension; compares selected story targets with ordinary primary targets and the same lemmas in sentence cards; separates token speed from distinct-lemma efficiency; audits target repetition/form variety, translation-scroll friction, and sentence-count accounting; recommends retaining stories with a provisional 35–45-token budget and paired Arabic/English reveal layout. |
| [context-diversity-decision-2026-07-31.html](context-diversity-decision-2026-07-31.html) + [context-diversity-decision-2026-07-31.md](context-diversity-decision-2026-07-31.md) | **Context-diversity feasibility and literature decision.** Every mapped content word counts equally, independent of primary-target scheduling metadata. Acquisition already uses highly varied sentences (87.65% distinct-sentence ratio; 91.01% of successful cross-day confirmations change sentence), while only 0.28% of those confirmations both change sentence and preserve the normalized Arabic surface form. A clean same-form acquisition trial has only 10 historical opportunities; a mature-word micro-randomization would require roughly 299 elapsed days for 80% power at a five-point effect. Decision: retain the existing diversity preference, do not activate an underpowered familiar-versus-novel trial, and use protocol-v2 plus the exact-form pilot to test whether simultaneous context and morphology novelty is excessive. Includes a pinned deterministic replay artifact and reproducible immutable-snapshot analyzer. |
| [longitudinal-learning-report-2026-07-30.html](longitudinal-learning-report-2026-07-30.html) | **Detailed interactive longitudinal report from 61,498 word-level judgments in 12,693 displayed sentences over 166 active days.** Every content word in a sentence contributes equally; primary/collateral and acquisition flags are scheduling provenance and nuisance controls, never inclusion rules. The corrected 16,122-outcome delayed panel finds a +6.1-point adjusted association for distributing repetitions across days, no independent retention gain from maximizing already-high sentence-context variety, 4.8- and 7.7-point penalties for unseen surface forms and verbs, and a -10.1-point vacation-spanning association beyond elapsed gap/history. A reconstructed randomized experiment (172 analyzable words) finds that card-first improved the first acquisition sentence judgment by 23.4 points but did not establish a delayed-retention advantage. Four forward-chained folds show full all-word histories substantially outperform recency-only prediction (Brier .0895 vs .1073; AUC .843 vs .637). The report also distinguishes immediate failure repair from later confirmation, quantifies POS-specific form transfer, detects the June 22 delivery-regime shift without supplying the vacation date, and documents why historical off-policy selector evaluation is not identifiable. A literature-benchmark section now estimates 12.68 latest-clean ≥7-day words per active day and 0.32–0.36 per timed presentation-minute, compares Alif with repeated-retrieval, incidental-reading, spacing, and the closest published multiword-sentence SRS results, and audits which design choices are supported, unvalidated, or contradicted. Every graph includes its denominator, operational definitions, exact-value table, adjusted-versus-raw distinction, alternative explanations, evidence strength, and bounded algorithm implication. |
| [longitudinal-learning-research-plan-2026-07-30.md](longitudinal-learning-research-plan-2026-07-30.md) | **Research-paper-style protocol for the full 100+ day, N-of-1 word-learning record.** Defines claim boundaries, ten pre-specified hypotheses, six analysis grains, clean unaided-recognition and demonstrated-gap outcomes, immutable data/epoch reconstruction, 14 historical and prospective analyses (spacing, context/form transfer, acquisition, bulk intake, sentence load, sessions, vacation recovery, Arabic morphology/confusions, collateral credit, latency, tashkīl, and FSRS calibration), clustered uncertainty and falsification checks, planned figures, instrumentation, product decision rules, and a phased implementation path. |
| [longitudinal-learning-phase2-methods-2026-07-30.md](longitudinal-learning-phase2-methods-2026-07-30.md) | **Methods and next-experiment specification grounded in spaced-practice, target-trial, marginal-structural-model, micro-randomized-trial, off-policy-evaluation, and Arabic morphology research.** Defines the canonical all-word history clock, an immutable decision/candidate/presentation log, a target trial for spacing, and six concrete prospective experiments covering exact-form transfer, delayed confirmation after failure, tashkīl fading, spacing/defer, sentence load, and a sharper intro-card replication. Includes eligibility, arms, stored randomization probabilities, proximal and delayed outcomes, guardrails, dependence-aware analysis, stopping, and reporting rules. |
| [analysis-2026-07-28-learning-update.md](analysis-2026-07-28-learning-update.md) | **Post-vacation learning update against a fresh, immutable production snapshot.** Recovery is working (strict main FSRS 912→708; actionable Box 1 136→85) but still active because Box 1/2 remain overloaded. Identifies lateness as the dominant retention tax, rejects another batch import/global FSRS retune, measures the July 15 and Kalīla cohorts, replaces optimistic OCR coverage with context-sensitive Rijāl/*Momo* ranges, finds the exact-surface pilot stalled, and discovers that all 243 hand-vetted *Momo* corpus sentences remain inactive because production cron never enabled opt-in corpus enrichment. Records PR #232's deployed scoped-runner hardening and copied-snapshot rehearsal plus PR #234's exact three-lemma dictionary-only curation. Corpus preparation/retry and activation remain separate confirmation boundaries and have not run. |
| [alif-learning-system-proposal-2026-07-25.md](alif-learning-system-proposal-2026-07-25.md) + [learning-metrics-spec.md](learning-metrics-spec.md) | **Whole learning-system proposal and frozen WP0 metric definitions.** Reconciles acquisition congestion, selector allocation, FSRS calibration, rapid retry, intake pressure, and retained-learning outcomes. The reviewed revision preserves equal primary/collateral word-memory validity while keeping the primary-only recovery effort gate, splits fast/deep validation lanes, defers physical counter restructuring, records retry conformance v2, and defines the deterministic read-only baseline contract used by `scripts/analyze_learning_system.py`. |
| [learning-system-wp01-validation-2026-07-25.md](learning-system-wp01-validation-2026-07-25.md) | **WP0/WP1 validation record.** Pinned production snapshot/log identities, independent SQL reconciliation, strict `mode=ro&immutable=1` proof, byte-identical double run, test results, baseline findings, limitations, and open checks. Generated artifacts live under `baselines/learning-system-2026-07-25-v2-foundation/`. No behavioral or production-data changes. |
| [intake-impact-preview-validation-2026-07-25.md](intake-impact-preview-validation-2026-07-25.md) | **WP8 read-only intake preview and July 15 backtest.** Classifies candidate cohorts, exposes Box-1/maximum-FSRS additions, and compares staged admission in recent capacity units. The backtest validates deterministic risk disclosure but rejects the success-conditioned four-review reference as an unconditional workload forecast; selector replay is still required for first exposure, graduation, retention, and displacement. Generated artifacts live under `baselines/intake-preview-july15-backtest/`. |
| [intake-cohort-trajectory-validation-2026-07-25.md](intake-cohort-trajectory-validation-2026-07-25.md) | **Observed 202-word intake trajectory.** Median admission→first review 51.67h, p90 155.17h; only 36.6% first-reviewed by day 1 and 76.7% by day 5. At 10.46 days, 88/202 had graduated, 96 remained acquiring, and 24 were suspended. Collateral rows were 78.7% of evidence and remain fully valid. Artifacts: `baselines/intake-cohort-bookifier-2026-07-15/`; integrated preview: `baselines/intake-preview-july15-backtest-v2/`. |
| [selector-s1-replay-validation-2026-07-25.md](selector-s1-replay-validation-2026-07-25.md) | **Bounded S0/S1 selector replay — S1 rejected before shadow.** S1 correctly scanned past unserviceable priority obligations and grew the opening block from two to four cards, but displaced multi-word set coverage: mean due coverage -2.42, with 6/12 paired regressions and severe losses at five-card limits. Defines the coverage-budgeted S1b follow-up. Artifacts: `baselines/selector-s1-bounded-2026-07-25/`. |
| [selector-s1b-replay-validation-2026-07-25.md](selector-s1b-replay-validation-2026-07-25.md) | **Coverage-budgeted S1b replay — coverage passes, workload fails.** Base due coverage improves by 7.75 words/request with 0/12 regressions, but later acquisition repetition raises returned workload by 6.75 cards on average and grows 11/12 requests. Rejects S1b before shadow and specifies workload-neutral S1c. Artifacts: `baselines/selector-s1b-bounded-2026-07-25/`. |
| [acquisition-graduation-success-gate-validation-2026-07-25.md](acquisition-graduation-success-gate-validation-2026-07-25.md) | **Correctness fix: acquisition cannot graduate on rating 2.** Found 2/2,106 production graduations on non-success ratings, including a July 15 cohort word graduating through Tier 3 at 3/5 cumulative accuracy. Adds a narrow `rating_int >= 3` gate with an exact regression fixture; no threshold, credit-role, retry, schema, or historical-data change. |
| [acquisition-graduation-retention-validation-2026-07-25.md](acquisition-graduation-retention-validation-2026-07-25.md) | **Reproducible observed-retention audit for 187 recent graduations.** Reports episode evidence, delivery denominators, and 1/3/7-day sentence recall by graduation reason. `perfect_accuracy` is a validation signal (66.7% at ≥1d, 58.3% at ≥3d), not a causal result; no threshold change is justified before versioned event replay. Artifacts: `baselines/graduation-retention-2026-07-08-to-25/`. |
| [acquisition-evidence-replay-validation-2026-07-25.md](acquisition-evidence-replay-validation-2026-07-25.md) | **Bounded event-decision replay for spacing-aware graduation evidence.** A prior-day gate would defer 9/23 perfect-accuracy and 0/17 high-accuracy decisions; deferred observed 3-day recall is only 2/4, so no threshold change is justified without queue/workload simulation. Reconciles re-entry boundaries and detects the single pre-v2 retry-counter transition. Artifacts: `baselines/acquisition-evidence-replay-2026-07-08-to-25/`. |
| [fsrs-calibration-segmented-validation-2026-07-26.md](fsrs-calibration-segmented-validation-2026-07-26.md) | **Corrected, segmented FSRS calibration.** Separates Alif strict success (`rating>=3`: -11.8pp vs prediction) from FSRS's actual recall target (`rating>=2`: -7.0pp). The FSRS gap is -4.1pp for post-acquisition cards but -22.5pp for legacy/untracked cards and -14.5pp in Relearning, rejecting a global retune. Pins production's FSRS 6.3.1 and adds config telemetry in the workspace. Artifacts: `baselines/fsrs-calibration-segmented-2026-03-27-to-07-25/`. |
| [established-lapse-recovery-validation-2026-07-26.md](established-lapse-recovery-validation-2026-07-26.md) | **Workload-neutral established-lapse lane.** Validates a bounded later-slot swap that improves recent-failure coverage without increasing card count or regressing due coverage, breadth, quality, duplication, or acquisition-repeat liability; implemented by PR #226. |
| [assisted-lapse-box1-efficiency-validation-2026-07-27.md](assisted-lapse-box1-efficiency-validation-2026-07-27.md) | **Rating-2 assisted-lapse and Box-1 efficiency validation.** Preserves the learner-facing yellow rating while applying FSRS Again prospectively at 0.90 retention with no immediate relearning step, and reduces planned Box-1 exposure from four to two without losing base due coverage; implemented by PR #227. |
| [graduation-fsrs-policy-alignment-validation-2026-07-27.md](graduation-fsrs-policy-alignment-validation-2026-07-27.md) | **Graduation scheduler alignment.** Moves root-boosted graduates onto the shared 95% FSRS policy instead of the older ~8-day initial due date; implemented prospectively by PR #229 with no historical card rewrite. |
| [rating2-prompt-function-homographs-2026-07-27.md](rating2-prompt-function-homographs-2026-07-27.md) | **Persistent yellow-cause capture plus lemma-aware function homographs.** Keeps optional cause capture attached to the exact yellow token and makes all learning/analysis consumers honor `function_word_override`; implemented by PR #231. |
| [learning-system-overnight-handoff-2026-07-26.md](learning-system-overnight-handoff-2026-07-26.md) | **Consolidated implementation/validation handoff.** Lists every accepted, rejected, and deferred change; exact test status; safe PR/deployment sequence; rollback posture; and ten open questions for independent agent review. |
| [analysis-2026-07-25-rapid-reexposure-proposal.md](analysis-2026-07-25-rapid-reexposure-proposal.md) | **Rapid re-exposure after failure: data + design proposal.** 120-day failure→gap→retention analysis (3,762 failures): best downstream recall at 10 min–24 h re-exposure, massed-practice inflation <10 min, and only 6.6% of FSRS primary failures re-seen within 2 h today. Waffara (4300) case study: 0/4, all collateral, no intro card ever. Proposed 3-tier delivery of the already-stored +5/+10 min due dates and asymmetric credit rules; implemented by PR #220, amended same day, then repaired/frozen as protocol v2 by PR #223. |
| [eval-hook-quality-round2-2026-07-20.html](eval-hook-quality-round2-2026-07-20.html) + [eval-hook-quality-56sol-2026-07-20.html](eval-hook-quality-56sol-2026-07-20.html) | **Memory-hook quality evals (2 rounds, 60 ratings)** that produced the 2026-07-20 mnemonic re-enable: gpt-5.6-sol generation, recognition-direction full-cover prompt (round 2), and the calibrated 3-check storage judge (anchor+enacted+trigger; 85% show-recall, bad-leak 32%→18%). See the 2026-07-20 experiment-log entry. |
| [analysis-2026-07-20-post-injection-checkup.md](analysis-2026-07-20-post-injection-checkup.md) | **Post-injection checkup, day 5 after the 202-word bookifier add.** Confirms intro cards are Box-1 first-teach (not new intake; 0 automatic starts since 07-15), all three recovery gates correctly tripped, cohort landing (35/202 graduated, 65% accuracy), sentence supply healthy (224/226), and a ~3-week dig-out at ~250 reviews/day. No changes — PR #208 evaluation windows still running. |
| [analysis-2026-11-18-resolver-collisions.md](analysis-2026-11-18-resolver-collisions.md) | **Running-text resolver: why 50 of 188 book tokens matched the wrong word.** Layer-by-layer traces on a production snapshot, ten mechanism classes, caller matrix, ranked fixes with replay numbers, and the outcome of the provenance + clitic repairs shipped the same day. Fixture: `backend/tests/fixtures/resolver_collisions_2026_11_18.json`. |
| [spec-2026-07-15-lookup-clitic-collision.md](spec-2026-07-15-lookup-clitic-collision.md) | **Lemma-lookup citation-form collisions: spec → findings (§7) → outcome (§8).** 18 documented /add collisions (لاحظ→حَظّ, كناس→نَاس). Investigation refuted the clitic-strip hypothesis: 16/18 from the greedy CAMeL last resort. Fix A (citation-strict `lookup_lemma_citation`, PR #212) shipped + deployed 2026-07-15; remediation swept 121 mis-mapped SentenceWords → 4 residue. Fixtures/traces: [lookup-collision-findings-2026-07-15.json](lookup-collision-findings-2026-07-15.json). Open: Fix B (shared-path MLE gating), FCE-intake linking, 62 corrupt bares. |
| [analysis-2026-07-14-momo-readiness-volume-sweep.md](analysis-2026-07-14-momo-readiness-volume-sweep.md) | **Momo readiness + daily-volume sweep.** OCR-sampled coverage of the user's Momo PDF against fresh prod data: **87.3% now, 95% after ~50 targeted words** (vs Bamboo Stalk 83.7%) — the YA reading goal is close. Real per-card time (24.7s median) → volume time costs. 45-day real-stack simulations at 30/50/100/150 cards/day + skip variants (data `simdata_volume_2026-07-14/`); sim-harness perf lessons (missing `sentence_words.lemma_id` index, expire_on_commit, page-cache-vs-DB-size). |
| [analysis-2026-07-14-recovery-health-check.md](analysis-2026-07-14-recovery-health-check.md) | **Recovery health check, day ~9 of post-hiatus recovery.** Verified learning + generation logs and live gate state: word accuracy 40%→87%, intros throttled to 0–5/day by the 750 strict-FSRS trigger, leech reintro admission correctly closed at Box 1 ≥20, quality gate + Codex→Claude failover healthy. No action needed. |
| [analysis-2026-07-10-rijal-abu-qays-readonly-import-rehearsal.md](analysis-2026-07-10-rijal-abu-qays-readonly-import-rehearsal.md) + [rijal-abu-qays-import-dry-run-2026-07-10.json](rijal-abu-qays-import-dry-run-2026-07-10.json) | **Rijāl fī al-Shams (Abu Qays) read-only import rehearsal.** 89 aligned pairs / 1,807 tokens mapped against a backup of production with no writes: 216 tokens left unmapped and 179 ambiguous choices, so raw mapping is not activation-safe; readiness probe 85.6% immediately readable. Import and activation not approved. |
| [analysis-2026-07-09-return-recovery-next-phase.md](analysis-2026-07-09-return-recovery-next-phase.md) | **Return recovery + next-phase learning analysis.** Read-only production snapshot/log audit, cold-recall bands, 650/750/850 recovery threshold simulation, 263-event leech admission replay, immediate re-suspension defect, contemporary/classical curriculum audit, and 260-yellow exact-surface analysis. Documents the 750 strict-FSRS trigger, bounded 8/day episode-local leech treatment, explicit primary-story metadata gate, migration-free 50/50 reading-form pilot, evaluation windows, deliberately unchanged policies, and the verified 2026-07-10 PR #208 deployment. |
| [analysis-2026-02-09.md](analysis-2026-02-09.md) | Early learning data analysis |
| [analysis-2026-02-10.md](analysis-2026-02-10.md) | OCR import analysis |
| [analysis-2026-02-11.md](analysis-2026-02-11.md) | Post-OCR accuracy analysis |
| [vocabulary-acquisition-research.md](vocabulary-acquisition-research.md) | General vocabulary acquisition research |
| [cognitive-load-language-learning.md](cognitive-load-language-learning.md) | Cognitive load in language learning |
| [algorithm-implications.md](algorithm-implications.md) | Earlier algorithm design notes |
| [variant-detection-spec.md](variant-detection-spec.md) | LLM-confirmed variant detection specification |
| [bookify-kalila-dove-2026-04-22.html](bookify-kalila-dove-2026-04-22.html) | Bookify redesign session report — Kalīla & Dimna reader edition: font, CSS, two-tier highlights, sentence-pair alignment, introduce subcommand, 19 lemmas imported to prod. Includes timeline, misses, wins, lessons. |
| [bookify-renderer-spike-2026-04-22.html](bookify-renderer-spike-2026-04-22.html) | Bookify renderer spike — does paged.js beat WeasyPrint for per-page footnotes? Conclusion: no, paged.js silently drops 85-95% of body content; WeasyPrint handles 432 footnotes in 30s. Settles the renderer choice; do not reopen without restructuring HTML to break long paragraphs. |
| [decomposition-audit-2026-04-24.md](decomposition-audit-2026-04-24.md) | **Phase 1 lemma-decomposition audit** — read-only classification of all 2,905 prod lemmas via CAMeL MLE morphology, plus per-import-path code audit. Confirms quran_service.py:732-768 as primary buggy path (also backfill_function_word_lemmas.py). 161 compounds-with-canonical-in-DB (886 reviews) and 102 orphan compounds (385 reviews) found. Includes confidence tiers (HIGH/MEDIUM/LOW) and a recommended Phase 2 sequence. Companion JSON: `decomposition-classification-2026-04-24.json`. |
| [decomposition-backfill-progress-2026-04-24.json](decomposition-backfill-progress-2026-04-24.json) | **Phase 2 Step 3 output** (PR #47) — per-orphan outcome for the 102 orphan_compound backfill: 33 `created` (new canonical lemmas #3139-#3171), 67 `mle_error` (CAMeL false positives), 2 `already_canonical`. |
| [decomposition-regate-2026-04-24.json](decomposition-regate-2026-04-24.json) | **Phase 2 Step 4a-prime output** (PR #49) — re-gate of Step 3's 33 created canonicals with stricter prompt that explicitly warns about the CAMeL ة→3ms_poss failure. Result: 22 `bogus_mle_error` (deleted), 11 `confirmed_valid` (linked to orphans in PR #50). The stricter prompt in this JSON's generating script is the vetted template for any future CAMeL-MLE audit. |
| [alkitaab_part1_missing_2026-04-30.tsv](alkitaab_part1_missing_2026-04-30.tsv) | Remaining missing Al-Kitaab Part 1 benchmark rows after replacing exact-string benchmark matching with the validator-backed known-form matcher. Production snapshot result: 268/364 covered (73.6%), 96 rows still missing. |
| [learning-review-2026-05-03.md](learning-review-2026-05-03.md) | **Full learning review (last 21 days)** — 1,697 known words, 93.2% retention, 278 graduations vs 269 intros (net −9 = consolidating). Healthy across all top-line indicators. Six follow-up issues flagged: 12 acquiring words with no sentence, 211 in generation backoff (mostly common nouns), 305 encountered ULKs with NULL introduced_at, 10 starved acquiring words, 3 long-overdue FSRS words (max 67d), listening mode unused. |
| [generation-pipeline-investigation-2026-05-03.md](generation-pipeline-investigation-2026-05-03.md) | **Generation-pipeline post-mortem.** Backoff list grew 31→172 monotonically; Step A2 corpus enrichment at 22.4% kept (6,404/8,250 deactivated permanently); 596 self-correct empty-response failures since 2026-04-20; observability gap (new self-correct path emits no success events). Root cause: textbook_scan imports have `lemma_ar` ≠ `lemma_ar_bare` (different morphological forms), and the validator demands exact-form match on the bare. 5/6 today's failures were inflectional mismatches. Five concrete fixes proposed in dependency order. |
| [llm-usage-optimization-2026-05-11.md](llm-usage-optimization-2026-05-11.md) | **Claude Max / Limbic usage optimization.** Baseline from Limbic since May 10: 3,168 Claude Code sessions, 2.47M visible tokens, 28.95M cached tokens, $148.59 subscription-value estimate. Documents the shipped Limbic logging/stripping patch, Alif forms batching, corpus enrichment batching, batch verification rollout, deployment verification, rollback paths, and post-cron measurement criteria. |
| [aggressive-vocab-experiment-2026-05-04.md](aggressive-vocab-experiment-2026-05-04.md) | **30-new-words/day frequency-core experiment.** Production snapshot, due-debt diagnosis, sentence-density simulation, source-weight decision, rollout criteria, and stop rules for aggressive acquisition without sacrificing maintenance. |
| [sentence-generation-prompt-experiments-2026-05-04.md](sentence-generation-prompt-experiments-2026-05-04.md) | **Prompt/algorithm tournament for due-targeting efficiency.** Compares demand-weighted multi-target grouping, self-correct collateral, grammar lattices, corpus repair, and micro-scenes. Documents why the conservative 2+ target multi-target path shipped first. |
| [analysis-2026-05-10-lemma-learning-projections.md](analysis-2026-05-10-lemma-learning-projections.md) | **Lemma learning projection analysis.** Fresh production snapshot of 39,773 word reviews / 7,945 sentence reviews. Finds verbs, 11+ form lemmas, low root-family support, target-heavy exposure, unknown scaffolds, and authentic/book contexts predict worse projections. Recommends cached `learning_projections`, pair-level confusion telemetry, verb-aware acquisition, and sentence-level leech handling. |
| [spec-2026-05-10-learning-projection-interventions.md](spec-2026-05-10-learning-projection-interventions.md) | **Learning projection intervention design spec.** Prioritizes telemetry, acquisition-safe sentence policy, verb-aware intro/review treatment, pair-level confusion capture, sentence leech handling, and authentic-material staging. Includes experiment-history synthesis, trade-offs, rollout phases, stop rules, and first-PR scope. |
| [analysis-2026-05-10-hindawi-reading-path.md](analysis-2026-05-10-hindawi-reading-path.md) | **Hindawi children reading-path analysis.** Production snapshot against 6,465 imported corpus sentences plus the raw 167-book `children.stories` parquet. Finds imported sentence packs are close now (6,427/6,465 within <=3 unknown content items), while whole-book comfort is blocked by unmapped raw surfaces. Recommends a Hindawi Reading Pack flow and `لَيْلَى وَالذِّئْبُ` as the first full-book unlock pilot. |
| [spec-2026-05-10-hindawi-passage-promotion.md](spec-2026-05-10-hindawi-passage-promotion.md) | **Hindawi passage promotion implementation spec.** Handoff plan for promoting selected raw Hindawi 3-5 sentence windows into the existing `maintenance_passage` / `Sentence(source="passage")` review path. Covers CLI, validation, target selection, translation, duplicate checks, selector invariants, tradeoffs, and acceptance criteria. |
| [analysis-2026-05-11-post-deploy-learning-health.md](analysis-2026-05-11-post-deploy-learning-health.md) | **Post-deploy learning health and mini-story attribution audit.** Fresh prod DB/log check after the May 10 work. Confirms 7 grouped/passage reviews credited 117/117 expected schedulable lemmas, latest mini-story credited 13/13, services are active, no tracebacks or DB locks, and confusion candidate telemetry is present on synced reviews. Notes the remaining fine-attribution limitation: `ReviewLog.sentence_id` stores the primary passage sentence only. |
| [analysis-2026-05-17-acquisition-recovery.md](analysis-2026-05-17-acquisition-recovery.md) | **Acquisition recovery analysis.** Live five-day audit after the aggressive textbook/OCR intake: 107 new acquisitions, Box-2 due debt of 70, and 74 current Box-2 words whose first correct review happened inside the intro-card working-memory window. Documents the recovery budget, intro-card promotion gate, reset script, and tomorrow/three-day follow-up checks. |
| [analysis-2026-05-22-stale-pr-ideas.md](analysis-2026-05-22-stale-pr-ideas.md) | **Stale PR / idea triage.** Drove open branches/PRs to zero and re-evaluated five abandoned 2026-03-21 experiment PRs (#21–#25) against production data (44,741 reviews). Four dropped (dynamic session sizing, response-time signal, familiar-encountered gate, rasm confusable exclusion — all either obsolete or unsupported by data); #21 reframed into a memory-hook quality gate. Companion calibration page: `eval-hook-quality-2026-05-22.html`. |
| [eval-hook-quality-batch2-2026-05-22.html](eval-hook-quality-batch2-2026-05-22.html) | **Memory-hook quality calibration — batch 2.** Second calibration page (45 fresh hooks, after batch 1's 49) for the PR #21 memory-hook quality gate. Held-out Cohen's κ = −0.12 (worse than chance) and the accept/reject criteria *inverted* between batches, showing the quality boundary isn't reliably learnable — the evidence behind the 2026-05-22 decision to turn mnemonics OFF. |
| [analysis-2026-05-24-production-learning-data-repair.md](analysis-2026-05-24-production-learning-data-repair.md) | **Production learning data repair.** Documents the May 23-24 live SQLite cleanup: `al-` display-form fixes, fast-intro resets, stale acquisition-state cleanup, due/no-active sentence reactivation, history-preserving variant merges (`زَوْجة -> زَوج`, `تَهْتَمُّ -> اِهْتَمَّ`), suspended variant ULK cleanup, backups, and final verification. |
| [sentence-generation-prompt-experiments-polyglot-2026-05-24.md](sentence-generation-prompt-experiments-polyglot-2026-05-24.md) | **Polyglot sentence-generation stabilization.** Documents the retrieval-target correction, generated-over-book picker behavior, Greek prompt/morphology changes, Claude adapter fix, production backfills, deployment verification, and post-deploy generation runs (`73564479`, `d9b16148`). Final check: 149 retrieval targets, 429 active verified quality-passing generated sentences, next session 29 LLM / 0 textbook / 0 repeats. |
| [analysis-2026-05-29-polyglot-real-review-data.md](analysis-2026-05-29-polyglot-real-review-data.md) | **Polyglot (Latin/Greek) real review data vs Arabic assumptions.** 3,727 prod review rows (2026-05-20→29); supersedes the framing of the alternate-days analysis below. |
| [analysis-2026-05-29-alt-vs-both-scheduling.md](analysis-2026-05-29-alt-vs-both-scheduling.md) + [sim_alt_vs_both_2026-05-29.py](sim_alt_vs_both_2026-05-29.py) | **Latin vs Greek: alternate days or a little of both daily?** Simulation of splitting a small daily Polyglot budget; see [sim_box_tuning_2026-05-29.py](sim_box_tuning_2026-05-29.py) for the companion box-tuning sweep. |
| [analysis-2026-06-03-passage-efficacy.md](analysis-2026-06-03-passage-efficacy.md) | **Maintenance-passage efficacy re-run (the scheduled follow-up to `passage-efficacy-2026-05-13.md`).** Verdict: keep, raise the cap. Over 26d prod (596 passage word-reviews vs 11,334 sentence), the May-13 "passages 4× slower per word" does NOT replicate once idle outliers are filtered (n=8 artifact): clean-read ms/word is equal (4,103 vs 4,557), throughput is ~3× (15 vs 5 words/card), and band-stratified FSRS stability gains match-or-beat sentences in 4/5 bands (dead even in the dominant 60d+ band with 4× fewer lapses). Binding constraint is now the generation throttle (`MAX_RECENT=2`/12h). Also flags the instrumentation gap: the sync-replay path drops `parent_card_type`. |
| [analysis-2026-06-03-confusion-captures.md](analysis-2026-06-03-confusion-captures.md) | **First analysis of the confusion-capture data (PR #167), 36 captures over 1 week.** Picker *precision* is strong (21/21 picks in-list, 57% rank-0, median rank 0), but *recall* is the gap: of 15 free-text captures the picker had missed the actually-confused word 12/15 (resolved each typed meaning to a known lemma + re-ranked untruncated). Misses break down as ed≤1 matches truncated at the 8-visual cutoff (نام/صام rank 9, بث/بحث rank 8), same-root forms buried by the length-gap penalty (حساب/حاسوب rank 49), one un-modeled anagram (مبدأ/معبد), one nisba data-quality mask (جُحْري/جرح), and 2 pure meaning-misses correctly not surfaced. Mechanism taxonomy: **33% same-root derivational** (Form I/IV/VIII mix-ups) → argues for root-family contrast cards. Prioritized `confusion_service.py` fixes listed. |
| [analysis-2026-06-03-arabic-2week-health.md](analysis-2026-06-03-arabic-2week-health.md) | **2-week health check (growth + maintenance lens).** Healthy: 2170 known, 92.8% retention (94.8% 7d), 87d median stability, 14/14 study days. One leak: due-coverage deficit (79 due words with no reviewable sentence, 28 ≥8d overdue) — fixed same day. Diagnoses why intros run 5–11/day not 30: recovery throttle active + a `needs_manual_review` supply wall at rank 2000–3000 + mid-freq selection tier below OCR/story. Flags the dishonest "top frequency gaps" stat (function words / merged compounds / suspended). Drove the four-part growth+maintenance program. |
| [analysis-2026-06-03-arabic-frequency-lists.md](analysis-2026-06-03-arabic-frequency-lists.md) | **Deep-research sweep: lemmatized Arabic frequency lists for a Quran/classical+MSA curriculum.** Verdict: no single list serves the goal — it's multi-track. Buckwalter&Parkinson (no downloadable data + modern-only) and Aralex (not lemma-keyed, not free) are dead ends. The genuinely lemma-keyed free resources are Quran-specific: corpus.quran.com (3,680 ranked lemmas, GPL) and QuranMorph (hand-lemmatized, 4,616 lemmas). MSA options: Kelly (free, CEFR-graded, imperfect lemmatization) + SUBTLEX-AR (free, lemma+POS, subtitle/news). Recommends a Quran track from corpus.quran.com + Kelly scaffold; classical-literary track (OpenITI) is an open follow-up. Key caveat: external lists are only auto-lemmatized — our own lemma-mapping quality stays the real fix. |
| [analysis-2026-06-03-reading-readiness.md](analysis-2026-06-03-reading-readiness.md) | **How far from reading real Arabic books?** LLM-free coverage analysis (`scripts/reading_readiness.py`): tokenize → lemma lookup → ULK state → token-weighted coverage + unknown lemmas ranked by in-text frequency (biggest unlocks) + curve. Al-Sanousi *The Bamboo Stalk* (2012 contemporary novel, 73k tokens): **83.7% now → 91.5% after 500 words; 92% of its in-vocab gaps are already in the frequency core.** Ibrahim Ramzi *Bab al-Qamar* (1936 historical novel, 124k tokens): **80% now, only 88% after 500 words** (long tail of proper names + classical vocab). Kanafani *Men in the Sun* chapter (small excerpt): 84% → 96% after ~150 words. Key insight: across two *full* novels, register/name-density — not vocab size — sets the readiness curve → pick first reading material by curve shape, not prestige. Caveat: CAMeL proper-name detection imperfect → coverage is a lower bound. |
| [analysis-2026-06-03-classical-literary-frequency-track.md](analysis-2026-06-03-classical-literary-frequency-track.md) | **Go/no-go on a CLASSICAL/medieval literary frequency track (beyond Quran).** Deep-research sweep (OpenITI, arabiCorpus Premodern, Shamela, classical lemmatizers). Verdict: **no off-the-shelf lemmatized classical frequency data exists.** OpenITI is a usable raw-text base (~2.25B premodern words, CC-BY-NC-SA) but ships no lemmatization; its only frequency tool is surface-token counts. arabiCorpus Premodern is untagged/unlemmatized, no export, retiring 2027-07-01. Shamela "already lemmatized" claims (arXiv 1612.08989, OpenArabic/RAWrabica) refuted/unconfirmed. **No validated classical Arabic lemmatizer exists** — CAMeL ships MSA-only DBs. NO-GO for now; viable build path is an LLM-in-context lemmatization pass over OpenITI (mirroring polyglot's Greek/Latin). Companion to the Quran-track build (the `islamic` source). |
| [analysis-2026-06-03-throttle-simulation.md](analysis-2026-06-03-throttle-simulation.md) | **Recovery-throttle simulation across (volume × accuracy) profiles.** Grid over the real service stack seeded from prod. Finding: raising the intro throttle helps **only** the high-accuracy learner — `real_user` +53% known (71→109) at −2.8pt comprehension, while low-accuracy learners get no growth and a swollen Box-1 backlog. Decision: raise the *earned full budget* `8→30` (accuracy-gated), keep MID modest (4→8) and the trigger/accuracy floors unchanged — the raise must not touch the safety gate. |
| [analysis-2026-06-06-mature-words-fsrs-retune.md](analysis-2026-06-06-mature-words-fsrs-retune.md) | **Mature-word over-review analysis.** 69% of ≥60d-stability words reviewed within 14d at median 1.8d gap (vs ~80d schedule) because collateral exposure ignores the FSRS calendar; 76% of FSRS reviews are trivial R≥0.97 recalls. Do NOT redeploy optimizer weights (near-due assumption violated). The real lever is collateral-credit policy ("Lever 1"): stop FSRS-crediting trivial collateral recalls. Implementation brief at commit 800b6c43. |
| [analysis-2026-06-10-state-of-project.md](analysis-2026-06-10-state-of-project.md) | **Full state-of-project review (code + prod analytics).** Headline: net known-word growth collapsed ~95/wk → ~20/wk in W22–W24, traced to an unlogged 2026-06-03 server one-off (`/tmp/complete_tiers.py`) that bulk-promoted 227 words with `enforce_daily_cap=False` — 17% re-suspended within a week, acquiring backlog 138 (127 overdue). Also: rating 4 used 0 times in 53k reviews (FSRS has no "easy" signal → strengthens Lever 1), 51/611 due words have zero reviewable sentences (many inflected-form artefact lemmas), code-health audit (149 scripts, 42% one-off; `index.tsx` 5,284 LOC; Stats type drift). Prioritized R1–R5 + cleanup order. **⚠️ Headline corrected same day by the ground-truth doc below.** |
| [analysis-2026-06-10-two-week-ground-truth.md](analysis-2026-06-10-two-week-ground-truth.md) | **Event-level correction to the state-of-project headline — the learner was right.** 14 days of actual sentences/sequences: 266 first-ever words (~19/day), 302 started acquiring → 43% graduated + 40% progressing in ≤2 weeks, known stock +89/week (near-record), 91% of 1,238 distinct sentences shown once, suspended-word churn = only 5.5% of review volume. The grad−suspension "net" metric conflated stock and flow (only 20/132 suspended words were ever known; leech verdicts are rate-based so 2× volume just compressed time-to-verdict). New finding: recovery throttle pinned by exactly 9 unreviewable Box-1 phantoms (2 proper names since May 4 + 7 generation-dead rares) — the actual cause of "intros run 5–11/day not 30." Lesson: north-star = known-stock curve, never flow. |
| [analysis-2026-06-16-two-week-health.md](analysis-2026-06-16-two-week-health.md) | **Two-week health recheck + scheduled 06-17 watch-item verification.** Known stock 2,170→2,326 (+156/13d, ~84/wk) — north-star healthy, confirms stock-not-flow. 06-10 throttle fix (PR #198) verified: intros back to 5–19/day, `box2_due`=18 (<30), understood% recovered, no_idea=0. ⚠️ Headline problem: due-coverage deficit **widening** 8.3%→13.5% (57/421 due words with zero reviewable sentence); material-job queue dead-lettered (2,296 queued, 2,293 never attempted, oldest May 12, done last 7d=3) — R4 deficit-refill cron step still unbuilt. Real-recall 79.4% (composite 93.5% includes collateral), rating 4 still 0 uses. LLM 06-14 bad day (Sonnet 26% err) settled by 06-16. Open levers: R4 (now), queue cleanup, R3 leech-reintro, Lever 1 (needs sign-off). |

---

## Key Recommendations

### Core NLP Stack (all MIT-licensed, Python)

| Need | Tool | Why |
|------|------|-----|
| Morphological analysis, lemmatization, root extraction | **CAMeL Tools** (NYU Abu Dhabi) | Most comprehensive, MIT license, 100K+ lemmas, actively maintained |
| High-accuracy lemmatization | **SinaTools / Alma** | 90% F1, fastest (32K tok/s), MIT |
| Diacritization | **CATT** (Apache 2.0) | Best open-source accuracy, pip-installable, ONNX-exportable |
| Verb conjugation | **Qutrub** | Only mature open-source conjugator (GPL) |
| Spaced repetition | **py-fsrs** | Modern FSRS algorithm, better than SM-2 |

### Key Datasets (all free)

| Need | Dataset | Details |
|------|---------|---------|
| Word frequencies | **CAMeL Lab MSA Frequency Lists** | 11.4M types from 17.3B tokens |
| CEFR-level vocabulary | **KELLY Project** | Arabic word list with CEFR annotations |
| Root→derivatives mapping | **Arabic Roots & Derivatives** (SourceForge) | 142K records, 10K+ roots, CC BY-SA |
| Machine-readable dictionary | **Kaikki.org Wiktionary** | 57K Arabic entries, structured JSONL, weekly updates |
| NLP-oriented dictionary | **Arramooz** | SQL/XML/TSV formats, open source |
| Diacritized text | **Tashkeela** | 75M fully vowelized words |
| Sentence difficulty | **BAREC** | 69K sentences across 19 readability levels |
| Readability-scored vocab | **SAMER** | 40K lemmas with 5-level readability |
| Parallel sentences | **UN Parallel Corpus** | 20M Arabic-English pairs |
| Sentence pairs | **Tatoeba** | 8.5M pairs, CC BY 2.0 |

### Architecture: LLM + Deterministic Tools

The recommended pattern is **generate-then-validate**:

```
User knows words {W} →
  LLM generates sentence with target word T →
    Deterministic validator:
      1. CAMeL Tools: tokenize + lemmatize every word
      2. Check each lemma against user's known set {W}
      3. Verify exactly 1 unknown word (the target T)
    → If valid: present to user
    → If invalid: retry with feedback to LLM (max 3 attempts)
```

### Data Model (simplified)

Track knowledge at three levels:
- **Root level** — the 3/4-letter consonant root (e.g. ك-ت-ب)
- **Lemma level** — base dictionary form (e.g. كَتَبَ, كِتَاب, كَاتِب)
- **Form level** — specific conjugation/inflection (e.g. يَكْتُبُونَ)

Use FSRS scheduling independently at each level. Root mastery = aggregate of its lemmas.

### Suggested Tech Stack

- **Backend**: Python / FastAPI
- **Database**: PostgreSQL + Redis (for fast known-word lookups)
- **NLP**: CAMeL Tools + CATT + Qutrub
- **LLM**: Claude API (sentence generation, explanations)
- **Frontend**: React/TypeScript (or similar)

### Free API Highlights

- **Farasa REST API** — free morphology/diacritization (research use)
- **Azure Translator** — 2M chars/month free
- **Google Cloud TTS** — 1M chars/month free (MSA voices)
- **LibreTranslate** — self-hostable, unlimited
- **HuggingFace Inference** — free tier for AraBERT/CAMeLBERT models

### Risk: Diacritization Accuracy

Published benchmarks are inflated by data leakage (34.6% of a standard test set leaks into training data). Always test on your own MSA content. For educational materials, pre-diacritize and have human review.

### Walk audio (2026-11)

- `number-listening-2026-12/` — listening practice for numbers, years, decades and centuries in 19 voices: hear it, type the digits; live at https://arabic-sound-joins.pages.dev/numbers/
- `listening-phonology-2026-12/` — reference page with audio: how Arabic words join when spoken (waṣl, helping vowels, sun letters, pausal forms, endings to predict); live at https://arabic-sound-joins.pages.dev
- `grammar-checks-2026-12/README.md` — grammar checks: one Arabic word or sentence, four translations, one grammar point; the first 50 items, how they were checked, how to add more.
- `verb-endings-2026-12/` — lesson and quizzes with audio: which verb endings mark the doer and which the receiver (ـنا "we" or "us"), built on the grammar-check misses, and how plural ـوا is said (`index.html`, one self-contained file).
- `easy-pages-2-2026-12/` — easy pages 6-10 for timed paper reading, built around shortened weak verbs and I/you present forms (`build.py` renders `index.html` and `plain.html`); readings and underlined words are in `easy-pages-2026-12/readings.json`.
- `analysis-2026-12-18-resolver-patterns.md` — What the mapping check still corrects in the resolver's answers: the indefinite accusative and whole-word matches the marks contradict (two rules measured on a snapshot, built behind switches that are off), and the misreads neither reaches (وَفِي, عَمِّي, ابْنِي; addressed 20 December, experiment log "2026-12-20 (2)"). Replay scripts in `resolver-patterns-2026-12/` (`replay_switch.py`, `compare_snapshots.py`).
- `weak-verb-resolution-2026-12/SPEC.md` — proposal (18 Dec 2026): why shortened weak verbs resolve to the wrong word, measurements, design and tradeoffs; scripts `trace_forms.py` and `replay_stored_links.py`; `audit_generator.py` (generated forms against CAMeL) and `differential_replay.py` (resolver with the step off and on, over a snapshot).
- `weak-verb-resolution-2026-12/measure.py` — how the resolver and stored links treat weak verbs shortened after لم / لا (read-only, run on the server); brief in `handoffs/SESSION-HANDOFF-20261218-1230-word-identification-quality.md`.
- `listening-ladder-2026-12/readout-2026-12-05.md` — first-day Easy Listening readout (60 reviews): fast level rise, misses are conjugated verbs of well-known words.
- `listening-ladder-2026-12/voice-text/README.md` — what the Edge voice actually says vs the text (blind gemini-4-neon check), the respelling rules in `arabic_voice.py`, harness to re-measure.
- `listening-ladder-2026-12/README.md` — Easy Listening design: own firm-word sentences, difficulty features and logit model, Elo-style level targeting 80% understood by ear, outcomes and readouts.
- `voice-comparison-2026-12-04/README.md` — slower, clearer review audio: free Edge voices at −30/−35% against Gemini and OpenAI instruction-following TTS; word-by-word rejected (drops case endings); connected-speech forms explained; Quran-style options.
- `edge-voice-quality-2026-12-04/README.md` — round-trip check that the free Edge voice reads Alif's tashkeel (98% of in-word vowels, 90% of case endings, minimal pairs all correct); basis for Hear first.
- `walk-audio-2026-11/README.md` — why a second audio attempt, learner data, listening research with sources, the walk-episode design and pilot.
