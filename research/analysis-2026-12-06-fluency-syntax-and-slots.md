# Fluency, Syntax, Morphosyntax, and Non-Fungible Study Slots (2026-12-06)

Strategic review combining the repository's 10-month record (`experiment-log.md`, Nov 3 local prod snapshot, Nov 25–29 audits, Dec 4–5 Easy Listening readouts), a live-prod Dec 6 cross-check, and learner constraints for the next two months (Dec 6, 2026 → Feb 6, 2027).

**Two-month goal:** Move meaningfully toward confidently reading an MSA book and following MSA audiobooks/podcasts, while respecting how daily Arabic time actually works.

---

## 1. Current Baseline (Reconciled Through 2026-12-06)

- **Vocabulary momentum has recovered:** 161 words reached `known` in the 14 days since Nov 22 (~9–11/day net of seeded participles), including 81 Snap and Pre-read words.
- **Watch item — firm words dipped:** Words with FSRS stability ≥30d moved from **1,978 → 1,912** over the same two weeks as new young words entered. Any future review-load change must protect this young cohort and stop firm-word bleed.
- **Realistic coverage timeline (general adult MSA prose):** ~87–88% running-text coverage by 1 Feb 2027; ~95% (readable with effort) around April 2027; ~98% (comfortable, top 5,000) around August 2027.
- **Why the physical Macron biography still feels heavy:** Unknown words per page fell from ~40 to ~27, but **294 of 373 still-unknown words appear on only one page** (the book's irreducible long tail). Meanwhile several recurring Macron words are stuck in acquisition (`آخَر` rank 11, `بَدَا` rank 47) or suspended (`مَأْلُوف`, `حِقْبَة`, `اِحْتَلَّ`, four pages each). Snap has not been used since Nov 30, leaving 82 looked-up words unstarted and 80 absent from Alif; words noted on paper currently leak out of Alif.
- **No scheduler changes before Dec 9:** `book_frequency_v1` (live Nov 25, readouts Dec 9 & Dec 23), `frequent_word_intake_v1`, 40% acquiring reserve, and `verb_phrase_forms_v1` (readout late Jan) are actively running. Re-measure post-Nov-25 green-card rates, >rank-2,000 review share, and the firm-word dip on **Dec 9** before touching any SRS parameter.

---

## 2. Structural Gaps That Vocabulary Growth Alone Does Not Close

### A. The Syntax & Sentence-Length Chasm
Direct comparison of the last 2,000 reviewed Alif LLM sentences (`production.db`) against 1,492 sentences of real MSA prose (*Momo*, `tmp/momo_full_2026-07-15.txt`):

| Structural feature | Alif LLM sentences (n=2,000) | Real MSA prose (*Momo*) | Ratio |
|---|---:|---:|---:|
| Sentence length (median / p90) | 8 / 10 words | 17 / 61 words | 2–6× |
| Subordinators (`أن / لأن / عندما / بينما / حيث / رغم / إذا / لو / حتى / منذ`) | 13.3% | 44.2% | 3.3× |
| Negation (`لم / لن / ليس / لا / غير`) | 4.5% | 37.3% | 8.3× |
| Discourse connectors (`لكن / بل / إذ / قد / فقد / لقد / إلا / سوى`) | 4.2% | 32.2% | 7.7× |
| Relative clauses (`الذي / التي / الذين / مما / فيما`) | 3.0% | 9.5% | 3.2× |
| Multi-clause commas (`،`) | 32.7% | 59.5% | 1.8× |

Meanwhile `user_grammar_exposure` reports 99.8% / comfort = 1.00 across all 45 features due to passive sentence-level credit.

### B. Oral Decoding Speed & Phonological Endings
- Clean reading timing (live since Nov 21, `n=187`, 8-word app sentences) is ~28.5 wpm; normal spoken MSA runs ~110 wpm (Macron Page #24 Edge-TTS benchmark). A repeatable **200-word unseen book passage** baseline is still needed so reading speed is tracked on real prose, not app sentences.
- Learner observation (Dec 6): audio experiments revealed a large gap in mentally representing fuṣḥā grammatical endings and how words combine in connected speech—a gap where targeted ear practice yields rapid gains.

### C. Morphosyntactic Parsing ("Good-Enough Processing")
- Learner observation (Dec 6): frequently recognizes a word's general root/meaning while missing **verb vs. noun**, **subject vs. object**, or **singular/plural/person**.
- Exposure alone is slow here because world knowledge lets the reader guess the gist of short sentences while ignoring low-salience affixes and clitics (lexical preference). Short bursts of **forced-parsing minimal-pair comprehension** (same content words across options; only morphology decides the meaning) retrain automatic attention without requiring permanent SRS tracking.

### D. High-Frequency Verb+Preposition & Discourse "Skeleton Chunks"
- Chronic verb churners (`حَصَلَ`, `أَخَذَ`, `سَمَحَ`, `غَلَبَ`, `جَعَلَ`, `دَلَّ`, `تَعَلَّقَ`, `اِتَّصَلَ`, `أَصَابَ`, `أَلْقَى`) are largely high-frequency polysemous verbs whose real MSA meaning lives in **verb + preposition collocations** (`حصل على`, `سمح لـ`, `دلّ على`, `تعلّق بـ`, `قام بـ`, `أدى إلى`).
- Design split: **do not build phrase-level SRS** for transparent frequent phrases (like `بِجَانِب`, which exposure handles naturally and Word Cards already show). Instead, front-load noticing of the **~80–120 non-transparent MSA skeleton chunks** (light verb+prep + discourse pivots like `غير أن`, `إلا أن`, `مما أدى إلى`, `لا بد من`) via contrast/listening packs.

---

## 3. Non-Fungible Daily Time Slots & Constraints

Learner clarifications (Dec 6):
- **Background-agent engineering is not fungible with Arabic study time** (run while at work) and should be treated as prep leverage for study slots.
- **Post-reveal word study & confusion tagging are valuable learning**, not wasted overhead.
- **Physical book constraint:** Wants to read physical books he owns (currently mostly Macron-level; dislikes printing pages). May buy simpler physical MSA books in NYC in ~1 month.
- **Voice cost constraint:** ElevenLabs v4 credits are limited; voice variety for experiments and drills should use free Edge voices (`Zariyah`, `Fatima`, `Noura`, `Fahed`/`Hamed`).

| Slot | Real-world constraints | Best use (live now) | High-leverage experiments |
|---|---|---|---|
| **Silent phone (2–10 min)** | No audio, short bursts | Normal SRS + post-reveal word cards & confusion pairs (keep untouched until Dec 9 readout) | **Fast Eyes** unvocalized chunk flush; **Clause Unfolding** (20–40w sentences) |
| **Car / audio-OK phone (5–15 min)** | Audio + screen, active | **Easy Listening** (free Edge voice variety) | **Ear & Eye Forced-Parsing Drills**; Easy Listening multi-clause & verb-form rungs; **MSA Podcast/Audiobook Lines** (`Dialect Lines` UX on real MSA audio) |
| **Bedtime physical book** | Physical book primary, minimal iPhone, no printing | **Pre-read** next 5–10 Macron pages (closes paper-note leak; surfaces recurring Macron words + recurring leeches) + 3-min **zero-phone reread** of last 1–2 pages | Pre-score candidate physical MSA books with `reading_readiness.py` before NYC trip |
| **Evening walks (20–40 min)** | Pure audio, zero screen | Test existing **Macron Book Club Walk** + daily Walk episodes already in `/api/podcasts/feed.xml`; replay good episodes 2–3× | **Pre-Briefed real MSA podcasts/audiobooks** (5-min Zone-2 Arabic intro stitched onto real audio) |
| **Concentrated laptop (2–3×/wk, 20–30 min)** | Big screen + audio + focus | Weekly **200-word unseen book passage** timing baseline | **Synced Reading-While-Listening (RWL)** HTML player (`0.85× → 1.0×` + optional 3-min shadowing) |
| **TV / relaxed media** | Low-effort screen + audio | Dialect listening (`Dialect Lines`, `Egyptian Clips`, shows) — explicitly separate from fuṣḥā goal | — |

---

## 4. Immediate Experiments Built & Deployed (2026-12-06)

Zero DB/scheduler changes; all new audio uses free Edge TTS ($0.00 cost):
1. **Expanded phonology & forced-parsing site** (`research/listening-phonology-2026-12/`, live at `https://arabic-sound-joins.pages.dev`, 359 verified `Zariyah` clips):
   - **Tab 1 (Guide):** 7 original validated sections + 4 new sections (who did what / attached pronouns; verb vs. noun, passive & `u-` prefix; person, number & `لم/لن/لا` negation; MSA verb+preposition & discourse skeleton chunks).
   - **Tab 2 (Drills):** 44 forced-parsing minimal-pair items across 4 categories, toggleable between **By Ear** (44 items, audio hidden) and **Unvocalized Reading** (35 strictly unambiguous items).
   - **Tab 3 (Clauses & Fast Eyes):** 6 multi-clause unfolding passages (24–37 words each with referent/pivot notes + full audio) + 40-item **Fast Eyes** unvocalized chunk flush (`1.5s/2.0s/3.0s` pace bar).
2. **Synced Reading-While-Listening (RWL) Studio** (`research/rwl-studio-2026-12/`, live at `https://arabic-sound-joins.pages.dev/rwl/`, linked as Tab 4):
   - Exact word-by-word millisecond highlighting via free `edge-tts` `WordBoundary` (`Zariyah` + `Hamed`), speed pull (`0.70×–1.15×`) with live WPM readout, click-word seek, sentence translation/gloss drawer, sentence loop for shadowing, and built-in silent WPM timer.
   - Pre-loaded with two real pages from owned physical books: `غفوةٌ ذاتَ ظهيرة` p. 87 (207/207 exact WBs, ~108–110 wpm) and `الدُّمية` p. 123 (249/249 exact WBs, ~112–114 wpm).

---

## 5. Live Production Readout (2026-12-06 14:49 UTC — Day 11 of `book_frequency_v1`)

Read-only online SQLite backup on `alif`.

### Band Progress (Nov 25 baseline → Dec 6)

| Book-rank band | Firm (S≥30d) | Known (<30d) | Acquiring | Suspended | Not started | FSRS due |
|---|---:|---:|---:|---:|---:|---:|
| **1–500** | 366 (was 365) | 104 | 19 | **0** (was 1) | **0** (was 30) | 41 |
| **501–1,000** | 266 (was 273) | 113 | 31 | **8** (was 21) | **69** (was 91) | 71 |
| **1,001–2,000** | 403 (was 410) | 193 | 12 | 52 (was 44) | 315 (was 333) | 116 |
| **>2,000 / unranked** | 1,018 | 474 | 140 | 135 | — | 321 |

Overall canonical stock: 2,936 known (2,052 firm S≥30d + 884 known <30d), 202 acquiring, 93 learning, 91 lapsed, 195 suspended, 549 maintained FSRS due. Box 1 frequent occupancy is at its 40/40 cap alongside 96 tail words (97 Snap words total: 54 seen, 43 unseen).

### Pre vs. Post Nov 25 Review Quality

| Metric | Pre (Nov 18–24, 388 cards) | Post (Nov 26–Dec 6, 472 cards) | Change |
|---|---:|---:|---:|
| Fully green cards | 44.1% | **54.7%** | +10.6 pp |
| Collateral accuracy | 73.1% | **80.0%** | +6.9 pp |
| Primary accuracy | 79.4% | **83.5%** | +4.1 pp |
| Acquiring share of word reviews | 13.7% | **31.3%** | 2.3× |
| Effort in top-2,000 bands | 43.4% | **54.7%** | +11.3 pp |
| Effort >rank 2,000 | 56.6% | **45.3%** | −11.3 pp |

### Key Diagnostic Findings
- **Verb-seeded derived words (146 seeded Nov 25):** 60 distinct reviewed (179 reviews) → **63.1% green** (113/179) vs. **81.3% green** (74/91) on their parent verbs (−18.2 pp). Repeated misses: `مُسْتَوَى` (3×), `قائِم` (2×), `مُجْتَمَع`, `حُصُول`, `كائِن`, `خِدْمَة`, `حادِث`, `قارِئ`. **Action:** cap future seeded stability at 7–14 days instead of inheriting 100–290d.
- **Why firm words dipped:** 105 firm words dropped below S=30d vs. 62 young words crossing ≥30d (plus 16 newly suspended). Median overdue of dropped firm words was **−45.8 days** (not due yet; only 24/105 were >30d overdue). Band split of drops: 50 in `>2,000`, 24 in `1,001–2,000`, 18 in `501–1,000`, only **13 in `1–500`**. Driven by over-optimistically seeded derived words failing on first contact + not-due collateral misses on tail words.
- **Top 8 suspended leeches in Band 501–1,000:** `تَعَوَّد` (861), `قَيْد` (869), `لَجَأَ` (871), `دَلَّ` (879), `أَعَدَّ` (907), `مَنَح` (929), `حَقَّق` (980), `ضَمَّ` (981).
- **Easy Listening surge (208 reviews in 3 days: 60 / 66 / 82):** `theta` **0.37 → 3.40**; avg length **3.0 → 5.5 w**; Dec 5–6 accuracy **84.5–85.0%** on both `full` and `spoken` styles (beating model prediction by +6–7 pp, 0 odd-sound flags). `avg_rate` still pinned at −30% → refit `DIFFICULTY_WEIGHTS` once ~300 reviews are reached (~90 more cards).
- **Confusion pairs:** 166/177 scored attempts correct (93.8%), 0 misreads across 78 pairs.
- **Clean reading speed (app sentences):** Nov 21–28 (`n=174`) = **28.5 wpm**; Nov 29–Dec 6 (`n=132`) = **26.1 wpm**. **Hear first:** 6 cards total, 0 audio-only.

---

## 6. Physical Books Audit & Hamar Bibliotek Reservations (2026-12-06)

### 4 Owned Books Scored From Sample Pages (Nov 3 baseline; real Dec 6 coverage ~4–5 pp higher)

| Book | Genre | Sent length (med / mean / max) | Nov 3 baseline | Est. Dec 6 coverage | Fit |
|---|---|---:|---:|---:|---|
| **`غفوةٌ ذاتَ ظهيرة`** (Abdulaziz Al-Saqabi, Dar Al Saqi) | Contemporary Saudi novel | 14 / 14.8 / 25 w | 85.6% | **~90%** | **Best owned bridge book** |
| **`الدُّمية` (*Kukla*)** (Ahmet Ümit, Arab Scientific) | Detective thriller | 16 / 15.5 / 38 w | 84.2% | **~88%** | Strong #2 page-turner |
| **`قاموس لبنان`** (Alexandre Najjar, Dar Al Saqi) | Political/cultural dictionary | 28 / 40.2 / 105 w | 76.4% | ~81% | Macron-tier, modular entries |
| **`اليمننة`** (Lutfi Fuad Nu'man) | Dense political essay | 25 / 28.5 / 68 w | 73.7% | ~75% | Park until later |

### 3 Confirmed Hamar Bibliotek Reservations (Pickup at Hamar Hovedbibliotek)
1. **`Capuccino` (`كابتشينو`)** — Fāṭimah Sharaf al-Dīn (Dar al-Saqi, 2016, `tnr=712043`) — original Arabic YA novel, rich MSA dialogue.
2. **`Hīn ikhtafā al-naḥl` (`حين إختفى النحل`)** — Maja Lunde (*Bienes historie* in Arabic, 2016, `tnr=627673`).
3. **`Bienes historie : roman`** — Maja Lunde (Norwegian original, `tnr=564351`) — for low-friction parallel reading.

---

## 7. Baseline Assessment Plan & Prioritized Next Steps

### Light Monthly Baseline (Dec 7 → Jan 7 → Feb 6, ~8 min total)
1. **Reading (~4 min):** Time one unseen ~200-word book page silently (`⏱ Time silent read` on `غفوةٌ ذاتَ ظهيرة` p. 87 before playing audio, or first unseen page of `Capuccino`). Log: **WPM**, rough **blocking unknowns**, and **1-line comprehension note**.
2. **Listening (~4 min):** Listen once straight through a **2-minute real MSA podcast/audiobook clip** at `1.0×` with no text. Log: **URL + timestamp**, **rough % understood**, **1–2 sentences caught**, and **main breakdown**. Re-test same clip + fresh clip from same show on Jan 7 and Feb 6.

### Enjoyment-First Default Menu (No Decision Fatigue)
- **Silent phone:** Alif Sentence Review (keep scheduler untouched).
- **Car / audio-OK phone:** Easy Listening (ride momentum toward 300-review refit).
- **Bedtime physical book:** Whichever pulls you in (`غفوةٌ ذاتَ ظهيرة`, `Capuccino`, or `حين إختفى النحل` + Norwegian *Bienes historie*) + **Pre-read** next 5–10 pages + 2-min no-lookup reread of last page.
- **Evening walk:** Test existing **Macron Book Club Walk** + 1 daily Walk episode before building more walk formats.
- **Focused laptop:** Test `https://arabic-sound-joins.pages.dev` (4 tabs) — keep only what feels genuinely engaging and drop the rest.
- **TV / couch:** Dialect enjoyment only (separate from MSA goal).

### Ordered Next Build/Analysis Actions (Gated on Learner Signal)
1. **Dec 7 morning:** Record Day-0 reading + listening baseline; drop whichever tabs on `arabic-sound-joins.pages.dev` don't click.
2. **Dec 7 afternoon (post-pickup):** Snap first 5–10 pages of `Capuccino` & `حين إختفى النحل` → score live coverage + feed into RWL Studio (and Walk replays if Book Club Walk worked).
3. **Mid-week (~Tue/Wed):** Refit Easy Listening `DIFFICULTY_WEIGHTS` at ~300 reviews; cap future verb-seeded derived-word stability at 7–14 days; commit the 2026-12-06 research/prototype files to git.
