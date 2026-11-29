# Outside-View Reassessment & Zone-2 Listening Bridge — 29 November 2026

Read-only audit of the full 10-month production snapshot (`alif.db` through 2026-11-29 15:58 UTC, `polyglot.db`, 1,400 git commits, 420 experiment-log entries), corrected with the learner's off-app reading/media context, followed by a live `edge-tts` technical benchmark and four hands-free listening experiments on real snapped pages from the learner's physical Emmanuel Macron biography.

---

## 1. Ten-Month Live Production Snapshot (2026-02-08 → 2026-11-29)

| Measure | Value (prod `alif.db`) | Notes |
|---|---:|---|
| Active review days / active review time | **267 days / 141.7 h** | Wall time capped at 120 s/card |
| Sentence reviews / word reviews | **15,915 / 80,875** | Plus 24,550 `word_review_evidence` token rows (since Jul 27) |
| In-app running Arabic tokens (sentence review) | **106,641** | 94.2% LLM-generated (avg 8.5 words); 1.2% book/corpus; 87.5% of 13,585 sentences shown exactly once |
| Canonical vocabulary state | **2,881 known / 2,066 firm (S≥30d)** | Plus 200 acquiring, 194 suspended, 105 lapsed, 73 learning; stability p50=124.6 d, p75=394.7 d, p90=512.7 d |
| Clean sentence reading speed (`n=187` eligible) | **28.5 wpm** (median) | Mean 28.1 wpm; essentially unchanged from Sept 6 assessment (28–30 wpm) |
| All timed cards (`n=432`) reading vs wall time | **20.7 s / 29.4 s** (median) | Mean 25.2 s reading vs 35.7 s wall (~30% post-reveal overhead) |
| Snap pages (Nov 16–29) | **24 total / 23 unique** | 4,837 unique tokens (pages #1–8 Ottoman history; #9–24 Emmanuel Macron biography) |
| Fate of Snap-added lemmas (`n=156` distinct) | **75 unreviewed (48%)** | 118 still in Box 1; 12 reached `known` |
| Review effort by book-frequency band (Nov 15–29) | **51.9% beyond rank 2,000** | Top 1,000 got 27.8% (Sep–Nov: 52.2% beyond rank 2,000); 235 chronic churners (≥8 misses) consumed 8,063 encounters (10% of lifetime) |
| Dense-card collateral inversion (Nov 15–29) | **74.5% collateral vs 80.8% primary** | All-time was 90.5% collateral vs 79.8% primary; fully green cards fell to 41–53% (33.7% on cards 11–20) |
| POS & verb-tense gap (`word_review_evidence`) | **Verbs 80.0% (15.8% red)** vs **Nouns 90.7% (6.6% red)** | Present-tense (`ي/ت/ن` prefix) only 18.0% of verb exposures (`942/5,244`) yet **74.0% acc / 19.9% red**; 13/15 top chronic churners are verbs; hollow verbs 39.5% chronic churner rate; 35% of known verbs seen in ≤2 surface forms |
| Tashkeel rendering (last 60 days) | **98.4% mixed per-word** (`1,229/1,249`) | Only 16 sentences (1.3%) all-unvocalized; `tashkeel_stability_threshold = 90.0 d`; at `S 14–60d`, accuracy drops 89.3% → 74.2% (−15.1 pp) without tashkeel; toggle-on rate 0.6% |
| Confusion pairs anatomy (`n=69`) | **92.8% (64/69) look-alikes** | 29.0% same-root different pattern, 26.1% 1-letter neighbor, 24.6% 2-letter neighbor, 7.2% dot-only rasm, 5.8% vowel/shadda only |
| In-app audio exposure | **14 listening sentences (Feb only)** | 3,215 of 3,270 scheduled lemmas (98.3%) have `times_heard = 0` |
| Grammar telemetry | **99.8% / comfort=1.00 on all 45 features** | Passive sentence-level credit hides real syntax bottlenecks (only 6.7% of last 1,000 sentences have a relative pronoun) |
| Engineering footprint | **1,400 commits / 113,624 LOC** | 86 backend services, 26 routers, 195 scripts, 34 screens, 45 DB tables, 420 experiment-log entries (133 commits & 60 log entries in Nov vs 8.5 h review) |

### Crucial Off-App Context (Learner Correction, 2026-11-29)

The database alone understates actual Arabic exposure and misses real-world constraints:
1. **Substantial off-app reading:** Early on, the learner read two Arabic high-school textbooks (behind the 413 `page_uploads`), plus a bilingual short storybook, parts of *Momo* off-app, and currently reads the physical unvocalized Emmanuel Macron biography using Snap as a companion — which feels natural and motivating.
2. **Off-app media:** Regular Arabic dialect TV shows and subtitled TikToks.
3. **Real-world audio constraint:** In most daily situations where Alif is opened, playing phone audio aloud is awkward. **Short in-app audio clips do not fit daily life; longer 15–30 minute podcasts for dedicated walks/headphones do.**

### Key Takeaways That Still Hold

1. **In-app SRS friction points:** 48% of Snap-added Macron words sit unreviewed in Box 1 while >2,000-rank words take 52% of reviews; dense 4–6-word cards pushed green-card rate below 50%; present-tense verbs fail at ~20% red; `tashkeel_stability_threshold = 90 d` is more conservative than needed for a learner already reading unvocalized books.
2. **The listening cliff (Arabic & Chinese parallel):** Even on pages already read visually (Macron), the jump from silent text to spoken Arabic feels nearly unclimbable. Three bottlenecks stack: the ~2-second auditory working-memory buffer, lack of rapid multi-word acoustic cluster recognition, and 40+-word literary sentences (e.g., Macron Page #24's 44-word Jesuit sentence).

---

## 2. Live `edge-tts` Technical Benchmark (Macron Page #24, 2026-11-29)

Tested on the server (`/opt/alif/backend/.venv`, free Microsoft Edge neural TTS, $0.00 cost, no ElevenLabs quota):

- **Full unvocalized page (`snap_pages.id = 24`, 170 words, `ar-SA-HamedNeural`, `+0%`, `boundary="WordBoundary"`):**
  - Duration: **92.4 s (~110 wpm native pace)** · Size: **547 KB** · Exact timestamps: **170/170 `WordBoundary` events** · Token alignment back to `sentences_json`: **169/170** with zero drift (even handled embedded French `La Providence` cleanly).
- **6-voice reliability benchmark on Sentence 1 (22 words):**
  - `ar-SY-LaithNeural` (Male): 3.0 s, 61.6 KB, 22/22 WBs
  - `ar-SA-HamedNeural` (Male): 3.4 s, 76.6 KB, 22/22 WBs
  - `ar-SA-ZariyahNeural` (Female): 3.6 s, 78.2 KB, 22/22 WBs
  - `ar-AE-HamdanNeural` (Male): 3.9 s, 80.6 KB, 22/22 WBs
  - `ar-LB-RamiNeural` (Male): 6.2 s, 80.6 KB, 22/22 WBs
  - **`ar-EG-ShakirNeural` (Male): timed out twice (>15 s)** — exclude from defaults.
- **No iOS rebuild required** for future Snap audio work: `expo-av` with `PitchCorrectionQuality.High` rate scaling, `positionMillis` word tracking (`dialect.tsx`), and background playback (`podcast.tsx`) are already in the installed binary.

---

## 3. Four Hands-Free Listening Experiments on Real Macron Prose

All four prototypes used the learner's real **Macron Page #24** and free `edge-tts` (`ar-SA-HamedNeural`, `ar-SA-ZariyahNeural`, `en-GB-RyanNeural`). Prototypes saved locally during the session for ear-testing.

| # | Format | Length | Design | Learner Ear-Test Result (2026-11-29) |
|---|---|---:|---|---|
| **1** | **Snowball Buildup** | 3:28 | 2–3 word clusters at `-22%` → English gloss only for unfirm words → cumulative clause merges → full sentence at `-12%` & `1.0×` | Promising for fragments/clusters, **but cognitive strain was intense — nearly exhausted after 3 min**; unsustainable for a 15–30 min walk. |
| **2** | **3-Stage Graded Ladder** | 4:02 | Stage 1 simple MSA retelling (~12% Macron vocab) → Stage 2 six key clusters → Stage 3 untouched Macron page | **Liked the simpler retelling best** ("could follow quite a bit, though not all"); still too dense/fast for relaxed walking. |
| **3** | **Interlinear Micro-Chunk** | 2:41 | 44-word Jesuit sentence split into 6 phrases (`AR -20% → soft EN → AR -10%`) → uninterrupted replay | Useful for unpacking a single monster sentence, but constant Arabic↔English switching is fatiguing over long stretches. |
| **4** | **Zone-2 "Book Club Walk"** | 5:07 | Two calm alternating voices (`Zariyah` + `Hamed`), **~98% ultra-firm vocab** checked against `alif.db`, zero English whiplash, high conversational redundancy, spacious turn pauses, **only 3 Macron words** (`الإقناع`, `الإكراه`, `صارم`) explained *in simple Arabic* (`يعني...`), plus one short 11-word authentic quote | **Breakthrough:** *"This seems to work quite well. I can understand almost everything without stretching… useful for me."* Flagged two unvocalized/`-20%` TTS quirks (`نعم` sounding like "naan", `بالضبط` like "bidat"). |

### Design Lesson: Zone-2 Endurance vs. Zone-4 Sprint

- Experiments 1–3 were **Zone-4 uphill sprints**: zero redundancy, rapid language-switching, and ~12% unfamiliar vocabulary (listening needs **~97–98% known words** because the ear cannot look back).
- Experiment 4 unlocked sustainable walking comprehension by combining **authentic book motivation** (Macron pages the learner is actively reading) with **Zone-2 spoken redundancy** (two alternating voices rephrasing each idea 2–3 ways in firm words, in-Arabic `يعني...` glossing, and short authentic quotes instead of 44-word paragraphs).
- **Pronunciation fix for full episodes:** Fully vocalize (`تشكيل`) the Arabic script — especially short interjections (`نَعَمْ`, `بِالضَّبْطِ`, `صَحِيح`) — and ease TTS speed from `-20%` to **`-16%`** (less consonant smearing while preserving relaxed `0.85 s` turn pauses and `1.8 s` section breaks).

---

## 4. Live Pilot Episode 1 & Next Steps

### Deployed to Prod Podcast Feed (2026-11-29)
- **File:** `/opt/alif/backend/data/podcasts/walk-macron-book-club-1-20261129-2030.mp3` + `.json`
- **Specs:** **15.9 min** (`954 s`, `11.2 MB`), **89 fully vocalized turns**, **1,184 running Arabic words**, `$0.00` via free `edge-tts` (`ar-SA-ZariyahNeural` + `ar-SA-HamedNeural`, `-16%` / `-18%`, `0.85 s` turn pauses, `1.8 s` section breaks). Zero DB mutations; read-only against `alif.db`.
- **Content:** Four sections covering the learner's recent **Macron Snap pages #14–24** (doctor parents, father/son Greek & philosophy + politics quote, piano exam & reading at age five, freedom / persuasion vs. coercion quote / *La Providence* Jesuits) + 30-second recap of spotlighted words (`شَغَف`, `قُسَاة`, `مَحْظُورَة`, `ذَاكِرَة خَارِقَة`, `حَوَاجِز`, `الإِقْنَاع`, `الإِكْرَاه`, `صَارِم`).
- **Verified live:** Appears first in `/api/podcasts/feed.xml` (Alif Walk RSS), listed in `/api/podcasts`, serves HTTP `206 Partial Content` `audio/mpeg`.
- **UI cleanup (same day):** Restored **Podcast** to the bottom tab bar and moved **Parallel Reading** and **Languages** (Arabic side; stays in Polyglot mode so switching back works) into the **More (`...`)** menu.

### What to Evaluate After the Walk
1. Did comprehension stay comfortable across the full 16 minutes without mental fatigue?
2. Did full tashkīl + `-16%` fix the `نَعَمْ` / `بِالضَّبْطِ` consonant clipping?
3. Was `-16%` with `0.85 s` pauses the right pace, or faster/slower?
4. **If it holds up:** Add `--tts edge` and `--from-snaps <ids>` ("Book Club Walk") to `backend/scripts/generate_walk_episode.py` (reusing the existing running-text `Verifier` and `FIRM_DAY_STEPS`), generate Episodes 2–3 for earlier Macron/Ottoman snaps, and consider pausing non-essential SRS plumbing changes while building listening + book-reading volume.
