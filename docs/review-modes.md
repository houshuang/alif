# Review Modes

## Sentence-First Review (primary mode)
Reviews are sentence-centric: greedy set cover selects sentences that maximize due-word coverage per session.
1. `GET /api/review/next-sentences` assembles session via 6-stage pipeline (fetch due → candidate sentences → comprehension-aware recency filter → greedy set cover → easy/hard ordering → fallback word-only cards)
2. **Every word in a reviewed sentence gets a full FSRS card** — including previously unseen words. No more encounter-only tracking. Words without existing FSRS cards get auto-created knowledge records.
3. Ternary ratings: understood (rating=3 for all) / partial (tap to cycle: assisted recognition=rating 2, missed=rating 1, rest=3) / no_idea (rating=1 for all). Rating 2 means retrieval failed before reveal but recognition succeeded afterward; mature FSRS words receive a soft-lapse update without an immediate retry, while acquiring words remain in their box.
4. **All words reviewed equally**: every word in the sentence gets an FSRS review based on the user's marking. The scheduling reason for selecting the sentence is irrelevant — unmarked words get rating=3, just like completing a story or scanning a textbook page. The `credit_type` field (primary/collateral) in review_log is purely metadata tracking which word triggered sentence selection; it does NOT affect ratings.
5. Falls back to word-only cards when no sentences available for uncovered due words
6. **Comprehension-aware recency**: sentences repeat based on last comprehension — understood: 7 day cooldown, partial: 4 hour cooldown, no_idea: 30 min cooldown (`sentence_selector.py` cutoffs). The rescue pass may reuse a recently failed sentence, but never bypasses the understood cooldown.
7. Inline intro candidates: up to 2 new words suggested at positions 4 and 8 in reading sessions (gated by 75% accuracy over last 20 reviews). **Not auto-introduced** — candidates are returned to the frontend for user to accept via Learn mode. No intro candidates in listening mode.

### Compact reading review layout

On sentence and passage reading cards, Arabic, English, and transliteration share
one scroll area. The selected word explanation and optional confusion entry sit
in a separate dock immediately above the bottom actions, so tapping a word in a
long sentence never requires scrolling to the end to find its explanation. The
word card is capped at 32% of the viewport height (256 points maximum) and scrolls
independently; minimizing collapses it to the restore control. It reserves its
space rather than covering text. The dock card shows the dictionary form with gloss,
pronunciation and POS, the parts of the sentence form, at most three forms (verbs: past,
present, masdar; the sentence's form is kept when it is another one), and the root
letters with up to three words of the same root, known words first, wrapping onto a
second line, followed by the root's meaning and the memory note. The pattern and the
full forms table are left to the full card. Its expand button opens a
scrollable full-card modal; tapping outside or Close dismisses it without
expanding the dock or reflowing the sentence. The modal includes forms, grammar,
root/pattern family, examples and available enrichment notes.
The comprehension-first modal presents the sentence surface and dictionary form,
relevant forms, the saved confusion pair (when supplied), phrases, then up to two
previous reviewed sentence contexts with the word highlighted. It excludes the
current sentence and prefers a difficult context plus a different successful one.
History loads only when opened; unavailable history offers retry while dictionary
help remains readable. Root/pattern material, language notes, and aggregate review
history use separate collapsed disclosures. Counts are not described as fluency. Revealed sentence Arabic uses a 56-point line height; the answer
divider and top padding are tighter. Long cards remain scrollable without moving
the bottom actions off screen.

Only the revealed reading card hides the navigation tabs. No idea and
Continue/Know All use the full bottom row above the device safe area. Tabs return
on the next front, auxiliary card, session completion, or navigation away;
listening keeps its existing tabs and spacing.

Optional failure reasons appear as a side rail: refresh = Forgot, shuffle =
Mixed, layers = Form. The conditional Vowels reason (word shown without tashkeel) remains available.
Each icon has a 44-point target, an accessibility label and a hover/focus legend.
Each reason is a toggle. Turning Mixed up on for a red or yellow word opens a dismissible
popover with an Arabic/English field and up to four suggestions; naming the word is
optional. Saving closes the popover; a second tap on Mixed up turns it off and drops
the named word. Red words can be named since 2026-11-25; a capture stores the word's own
rating (1 red, 2 yellow) and one for a word with no mark is dropped. There is no
duplicate bottom row and candidate lists never expand the reading layout.

The minus button minimizes the selected word explanation and its reason rail.
A small Word explanation control restores them; selecting another word also
opens its explanation. Minimizing never changes word marks, selected failure
causes, or review evidence.

### Hear first (2026-12-04)

A speaker icon beside the timer and tashkeel dot turns Hear first on or off (device
setting, `lib/review/hear-first.ts`, off by default). When on, each newly shown reading
card plays its sentence once with the Arabic hidden (layout kept) and shows Replay and Reveal
buttons in its place; the Arabic stays hidden until Reveal, so the learner can listen several
times and think first (learner request, 2026-12-04; the first version revealed on audio end).
Hold Replay for 0.6× speed. After Reveal a small play icon in the toggle row replays it. Revealing
lets the audio finish; a new card stops it. The
next three cards' audio is requested ahead so playback starts at once. Ratings, FSRS and
evidence are unchanged; the timing payload carries the exclusion `audio_first`, which also
marks these presentations for later analysis. A card answered, or turned to its translation
with Show Translation, while the Arabic is still hidden also carries `audio_only`: with the
rating, that records "understood from audio alone". `scripts/hear_first_report.py` counts both
by day and compares comprehension with ordinary reading cards. Audio comes from `/api/tts/speak`, which uses
the free Edge voice (`ar-SA-ZariyahNeural` at −30% since 2026-12-04, chosen by ear from `research/voice-comparison-2026-12-04`) while ElevenLabs is off. Turning it on mid-card hides and plays the
current card if it is still on its front side.

### Clean sentence reading timing

The small timer control beside the tashkeel dot discards timing for a distracted
presentation without changing the review. It never restarts a timer on text
already read, and a card revisited with undo is excluded. Timing starts only on the
visible, focused reading card (not behind the Today card or a pending quick check) and freezes
at first reveal or direct answer. Backgrounding, blur, navigation, clock gaps,
word help, marks, and front tashkeel toggles exclude the presentation.

Version-1 `reading_timing` survives offline submission and is stored separately
from legacy `response_ms` in `SentenceReviewLog.reading_timing_json`. The server
marks eligibility only for correct single-sentence reading cards with explicit
zero lookup/audio counts and complete validated protocol-v3 clean token evidence.
Legacy clients have no measurement. This signal never changes FSRS or ratings.
See `research/automaticity-2026-11-03/README.md` for the production baseline,
exclusion thresholds, limits, and observed confusion clusters.

### Pre-Sentence Cards

Before sentences begin, the session may include informational cards (no FSRS review — pure re-exposure):

**Grammar checks between cards (2026-12-20, `grammar_interlude_v1`).** After every fifth submitted
sentence card a grammar check takes the screen: one Arabic word or sentence and four translations.
A right answer returns to the sentences by itself; a wrong one shows the vowelled text, the Arabic
of each wrong option and the note until Next; the cross closes it unanswered. It is not a review
card: it is outside the session queue and card counts and has no scheduling effect. Mix-up pair
practice at the same boundary goes first.

1. **Grammar lesson cards** — if the session contains a grammar pattern the user hasn't seen
2. **Reintro cards** — for struggling words (seen 3+ times, never recalled). Info-dense layout: large Arabic + English + transliteration hero, flow chips (POS, clickable root chip → `/root/{id}`, clickable pattern chip → `/pattern/{wazn}`), FormsStrip, etymology, memory hook mnemonic (hidden since 2026-05-22), root family with "View all" link. Single "Continue" button — no self-assessment. Continue queues `POST /api/review/reintro-result` as an acknowledgement only; it never supplies learning evidence or changes FSRS/acquisition state. A card is returned only when an exact due-word sentence test is reserved within the next five visible cards; the frontend revalidates the pairing and distance for cached sessions. Backend: `_build_reintro_cards()` + `_reserve_reintro_tests()`, max `MAX_REINTRO_PER_SESSION` (3).
3. **Experiment intro cards** — A/B test (active 2026-03). Words in the `intro_ab_card` group get an info card before their first-ever sentence review. Same layout as reintro cards. Logged via `POST /api/review/experiment-intro-ack`. Backend: `_build_experiment_intro_cards()`, built in `_with_fallbacks()` after all sentence selection — only for words actually covered by session sentences (not all due words).

Cards are shown in the order above, then sentences begin.

### Post-Session Cards

After all sentences are reviewed:

1. **Wrap-up cards** — mini-quiz for acquiring + missed words. Info-dense layout matching reintro cards: Arabic on front, then reveals English + flow chips (POS, clickable root → `/root/{id}`, clickable pattern → `/pattern/{wazn}`), FormsStrip with transliterations, etymology derivation, memory hook mnemonic (hidden since 2026-05-22). Got it / Mixed up / Missed buttons (Mixed up opens the confusion picker and counts as Missed; see `docs/confusion-learning.md`). Backend: `POST /api/review/wrap-up`, response includes `root_id`, `root_family`, `forms_translit`, `pattern_examples`.
2. **Session summary** — reports review cards separately from child sentences, plus story-card count, Arabic running words, and reviewed-lemma judgments. Red/yellow word percentages are the primary outcome display; whole-sentence “fully understood” remains available in the API only as a length-confounded descriptive signal.

## Reading Mode
1. User sees Arabic sentence (diacritized, large RTL text)
2. **Front phase**: user can tap non-function words to look them up (calls GET /api/review/word-lookup/{lemma_id}). Tapped words auto-marked as missed.
3. **Lookup panel** (WordInfoCard, compact labelled rows since 2026-10-30): dictionary form + gloss + `translit · pos · CEFR`, then rows for the tapped form's parts (clitic pieces with English labels), the lemma's forms with the sentence form highlighted, pattern (tappable → `/pattern/{wazn}`), root + root family with knowledge dots (tappable → `/root/{id}`, `/word/{id}`), and one note. The meaning is shown immediately. Full etymology and memory hooks are on the word detail page. Scrollable when content overflows.
4. **Front-phase actions**: "Know All" (understood) / "No idea" (no_idea) / "Show Translation" (reveal back). If any word tapped, "Know All" changes to "Continue" (partial).
5. **Back phase**: triple-tap words to cycle state: off → missed (red, rating 1) → recognized only after reveal (yellow, rating 2) → off. Builds missed_lemma_ids + confused_lemma_ids. A yellow word also gets an optional cause panel immediately above the submit actions: **Just forgot**, **Mixed it up**, **Unfamiliar form**, and—only when that token was initially unvocalized—**No tashkeel** (“I knew it once the vowels appeared”). The panel names the exact surface, persists if focus moves to a red/clean word, switches when another word becomes yellow, and uses the word-info arrows to move among multiple existing yellow words. Just-forgot is exclusive; the specific causes can combine because an inflected form may also be hard specifically without vowels. Submitted `rating2_prompt_shown_sentence_word_ids` records which stable-token panels were actually rendered, independently of whether a cause was selected. **Confusion analysis**: when a word transitions to yellow ("did not recognize"), `GET /api/review/confusion-help/{lemma_id}` fires asynchronously. Returns up to four analysis layers: (a) morphological decomposition (color-band clitics + stem + form label), (b) form-aware visually similar words (target dictionary/surface form vs candidate dictionary/forms_json forms, edit distance + rasm skeleton + short-verb ranking, orange "Easily confused" card with reason/matched-form hints), (c) phonetically similar words (emphatic/pharyngeal confusion, purple "Sounds similar" card with confused-pair pills like ص≈س), (d) prefix disambiguation hint (green "part of root" or blue "is prefix" card for words starting with و/ف/ب/ل/ك). Layers (a) and (d) show as soon as the analysis lands; the candidate lists (b) and (c) plus the free-text "or type it" box stay hidden until the learner taps **Mixed it up** in the cause chips, and the box renders inside the same yellow panel (2026-07-29 — previously all three panels stacked at once and pushed the sentence off-screen). Analysis includes encountered and suspended words in the similarity pool, and candidate lemma IDs shown on yellow taps are carried into review telemetry when available. **Token evidence protocol v1**: every schedulable content token on a reading card submits its stable `sentence_word_id`, exact initially rendered form, default and actual tashkeel exposure, front/back toggle history, product rating, and optional causes. This records successes as the denominator as well as failures; repeated occurrences of one lemma stay distinct. It is measurement-only and does not alter the canonical rating, FSRS/acquisition update, workload, or primary/collateral validity. **Exact-surface pilot**: an eligible morphology-related yellow FSRS event is deterministically assigned control/treatment, with only one unresolved episode allowed per lemma. Treatment may reserve one later already-due reading slot for the same normalized form in a different sentence and make its canonical lemma primary; it never adds a card or changes the submitted rating/due date. Listening and acquisition are excluded.
6. **Back-phase actions**: "Know All" (understood) / "Continue" (partial, if words marked) / "No idea" (no_idea)
7. **Back/Undo**: after submitting, can go back to previous card — undoes the review (restores pre-review FSRS state via backend undo endpoint), removes from sync queue if not yet flushed, restores word markings/cause selections/tashkeel interaction state, deletes token presentation evidence, and removes/reopens exact-surface pilot trigger/outcome metadata tied to the deleted review
8. **Mature duplicate skip**: a later non-acquisition sentence may be skipped only when its primary and every due obligation already succeeded in the current session. Missing due metadata fails closed, variant outcomes merge at the canonical level with failures sticky, and any due acquiring word keeps every planned encoding repetition.
9. **Embedded passage reveal**: the front remains one uninterrupted Arabic passage. After reveal, each child sentence is rendered as an interactive Arabic block immediately followed by its English translation and transliteration, preserving global word indices for lookup and red/yellow marking without requiring scroll-back comparison.

## Listening Mode (real TTS via expo-av)
1. Audio plays from `/api/tts/speak`: cached ElevenLabs audio, else ElevenLabs when `ALIF_AUDIO_ENABLED=1`, else the free Edge voice `ar-SA-ZariyahNeural` at −30% (since 2026-12-04; before that Listening Mode was silent while paid audio was off)
2. Tap to reveal Arabic text — tap words you didn't catch
3. Tap to reveal English translation + transliteration
4. Rate comprehension
5. Listening-ready filter: non-due words must have times_seen ≥ 3 AND FSRS stability ≥ 7 days

## Easy Listening (Listening Ladder, 2026-12-04)

`app/ladder.tsx`, the Listen tab in the Arabic tab bar (Dialect Lines moved to More, 2026-12-04). Pure listening on short sentences of words the learner knows well (own stock, `listening_items`). Each card plays its sentence (free Edge voice, Zariyah, at the card's speech rate); tap the speaker to replay. Before answering, one row of three buttons: **Show Arabic**, **Translation**, **Understood** (by ear). After either reveal the row becomes **Missed / Partly / Had it**; "Had it" still counts as understood by ear (`ear_checked`), because the reveal is a check. The other reveal stays available as a link. Once the Arabic is shown, a small **Too hard even to read** link records `too_hard`: the sentence is retired and the listening level does not move, because it was not a listening failure. "Had it" is for understanding by ear only, not for understanding once the Arabic was read. **Translation** also shows the Arabic. About half the cards are played without case endings on content words (a "no endings" pill), as MSA interviews and podcasts are spoken; the rest keep every ending, as news reading and audiobooks do. Each sentence alternates between the two styles over hearings. Tapping a word marks it red (not caught) and opens the reading review's word card (`WordInfoCard` minimal, `lookupReviewWord`) in a dock above the buttons; a second tap clears it. Button colours and sizes follow reading review. The server picks cards in groups of five (three near 80% predicted understood by ear, one easier at ~92%, one harder at ~60%) from a difficulty model (length, syllables, word strength, form changes, clitics, connected-speech junctions, repetition, speech rate) and the learner's level, so it starts with the easiest, slowest sentences and moves up as answers come in; speed rises from −30% to normal once longer sentences are easy. No scheduling effects. Reviews queue on the device (`alif.listeningLadder.outbox.v1`) when offline. Design: `research/listening-ladder-2026-12/README.md`.

## Learn Mode
1. **Pick phase**: Shows 5 candidate words one at a time with info-dense scrollable card. **Hero section**: large Arabic word, English gloss, transliteration, flow chips (POS, CEFR level, frequency rank, tappable root chip → `/root/{id}`, tappable pattern chip → `/pattern/{wazn}`), FormsStrip with transliterations. **Info sections** (scrollable, only shown if data exists): memory hook (mnemonic hidden since 2026-05-22), etymology (derivation + pattern), cross-language cognates, root family with "View all" link, pattern examples (up to 4 sibling words with knowledge-state dots) with "View all" link, usage context, fun fact/cultural note. No play button (word-level TTS disabled).
2. Actions per word: Learn (introduces, starts acquisition), Skip, Never show (suspend) — fixed at bottom
3. Selection algorithm: 40% frequency + 30% root familiarity (peaks at 30-60% of root known) + 20% recency bonus (sibling introduced 1-3 days ago) + 10% grammar pattern coverage + encountered bonus (0.5 for words seen in textbook/story)
4. **Done phase**: Shows count introduced, CEFR level. No quiz — words get proper reviews through sentence-first review.

## Story Mode
1. **Generate**: LLM generates micro-fiction (2-12 sentences) using known vocabulary, random genre
2. **Import**: Paste any Arabic text → morphological analysis + LLM batch translation creates Lemma entries for unknown words (`source="story_import"`, `source_story_id` set). Proper nouns (personal/place names) detected by LLM are marked as function words with `name_type` instead of creating Lemma entries. Unknown vocab words become Learn mode candidates with `story_bonus` priority. No ULK created — Learn mode handles introduction.
3. **Reader**: Word-by-word Arabic with tap-to-lookup (shows gloss, transliteration, root, POS). Arabic/English tab toggle. Actions at end of scroll (not fixed bottom bar).
4. **Completion flow**: Complete (creates "encountered" ULK for unknown words — no FSRS card; submits real review only for words with active FSRS cards), Skip (only rates looked-up words), Too Difficult (same as skip)
5. **List view**: Cards with readiness indicators (green ≤3 unknown, orange, red), generate + import modals

## Quran Reading Mode
Verse-by-verse Quran reading interleaved with review sessions. Not a separate mode — verse cards appear among regular sentence cards with a distinct gold-accented design.

1. **Front**: Arabic verse (Uthmani tashkeel, Scheherazade font, 36pt with ~1.9x lineHeight for Uthmani diacritics) pinned at top, words laid out RTL (`flexDirection: "row-reverse"`). Attribution bar shows surah name + verse number. All words tappable — content words open full WordInfoCard (root family, pattern chip, navigation to word detail/pattern/root pages — same component as sentence review lookup), function words show gloss-only card. Prev/next arrows navigate between tapped words. Persistent highlights on looked-up words, removable by re-tapping. ActionMenu (Ask AI, flag lemma, refresh) available on ProgressBar. Uses shared `tappedOrder`/`tappedCursor`/`tappedCacheRef` infrastructure from sentence review. "Show Translation" button.
2. **Back**: Arabic stays visible (30pt), English translation (Sahih International) + ALA-LC transliteration (via `transliterate_arabic()` service, not the junk phonetic data from risan/quran-json) appear below gold divider. Looked-up words shown as summary pills. Three rating buttons: "Got it" (green) / "Partially" (amber) / "Not yet" (red).
3. **SRS**: Simple level-based (not FSRS). Level 0=unseen, 1-7=learning, 8=graduated. "Got it" advances level with intervals: 1d→3d→7d→14d→30d→60d→graduated. "Partially" drops 1 level, due in 2h. "Not yet" resets to level 1, due immediately. "Got it" button also available on front side (skip translation for known verses).
4. **Gating**: 2 new verses per session (max 5 total). Only introduced when non-understood backlog < 20. Only lemmatized verses can be introduced (ensures word data available for lookup).
5. **Lemmatization**: Lazy — `lemmatize_quran_verses()` processes next 20 verses when <10 lemmatized unseen remain. Uses existing pipeline (tokenize → lemma lookup → CAMeL fallback → LLM batch translation for unknowns). **Ta maftouha fallback**: when lookup fails, tries replacing word-final ت with ة and re-lookup — handles ~15 high-frequency Quranic spellings (رحمت/رحمة, نعمت/نعمة, etc.). **Hamzat al-wasl fallback**: `_hamzat_wasl_lookup()` restores dropped initial alef after proclitic stripping (بسم → ب + اسم). New Quran lemmas get general Arabic glosses + root detection + auto-enrichment (forms/etymology) via `_create_unknown_quran_lemmas()`. **Gloss guarantee**: 6-layer pipeline in `select_verse_cards()` ensures every word gets a gloss: function word dict → pronoun suffix decomposition → DB proclitic lookup → morphological lookup (38K forms) → LLM batch translation → transliteration fallback. Tests: `test_gloss_coverage.py`.
6. **Pipeline protection**: Quran-only lemmas created with `source="quran"`, ULK `state="encountered"`. They never auto-enter acquiring, never get intro cards, never get FSRS cards.
7. **Interleaving**: `buildInterleavedSession()` in `index.tsx` distributes verse slots at evenly-spaced positions among sentence + intro card slots.
8. **Data**: 6236 verses from risan/quran-json CDN. Sequential from Al-Fatihah. Tables: `quranic_verses`, `quranic_verse_words`.

## Today card (2026-11-18)

Batches continue automatically, so there is no end-of-session screen unless the learner
taps Wrap Up. In reading mode, after each finished batch of at least 5 cards (about every
10–15 cards) a Today card shows the UTC day's cumulative figures: cards, due words
(distinct words reviewed today that were due or the card's target), words correct %, new
words, words that moved up a box, graduations, and the known total. Continue returns to
practice; the card is logged as `card_shown` with `card_type="progress"` and gives no
review credit. Phrase follow-ups and quick checks wait until Continue (2026-11-20): the next
batch loads behind the card, and a word card used to render in its place.

### Confusion-pair teaching (deployed 2026-11-23)

Reason buttons (Forgot, Mixed, Form, Vowels) sit in one full-width row under the word
panel, icon and name side by side, with a 350ms long-press legend shown above the row (2.5s;
long-press never toggles the cause). More → Confusion pairs separates confirmed
pairs and manually entered descriptions needing matching. Checked contrast
lessons and two-exercise blocks can appear at sentence-submission boundaries,
with two normal reading cards between blocks. The next reading timer is held;
closing skips the pair for the session. Exercises and delayed clean-context
recognition produce separate pair progress, never word-level FSRS credit.
See [confusion learning](confusion-learning.md) for intake, status thresholds,
offline durability and the existing follow-up experiment interaction.
