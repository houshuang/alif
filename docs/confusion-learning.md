# Confusion learning (deployed 23 November 2026)

A pair is a learner-reported distinction between two canonical lemmas. Members are
stored in ascending ID order; reports in either direction share one pair. This is
separate from FSRS, word acquisition, sentence ratings and the fragment follow-up
scheduler. It adds teaching exposure, a co-intervention during the last days of the
`fragment_followup_v1` trial (ended 2026-11-25) and in any later trial on missed words.
Red-marked words can be named since 2026-11-25 (the hold protected the trial); their
captures carry rating 1 and enter pairs, lessons and sentence selection like yellow ones.

## Intake and manual text

`POST /api/confusions/refresh` imports unlinked captures, idempotently. Selected
word IDs link directly after canonicalization. Free text is stripped of invisible
direction marks and retrieved against the existing vocabulary with
`limbic.hippocampus.resolve` (Arabic forms and English gloss aliases). Only an
unambiguous exact/folded hit at score >= .93 with > .02 separation auto-links;
fuzzy candidates are confirmation choices only. A description also matching the
failed word never auto-links another word. English text found as a whole word in
more than one gloss never auto-links (2026-11-29): "Donkey" typed for أَبَانَ had linked
حِمَار ("donkey") although the look-alike أَتَان ("female donkey") was meant. Such a
capture asks for confirmation, with the sharing words ordered by resemblance to the
failed word (same letter shapes without dots first, then spelling). “Forgot”, “Forget”, “No idea”, etc. are
retained as forgetting notes, not fabricated lexical pairs.

More → Confusion pairs has separate Pairs and Needs matching views. A manual entry
can be searched in Arabic/English, confirmed against an existing word, or marked
as a forgetting note. Search (`lexical_candidates`, 2026-11-27) also matches
plain-letter transliteration ("saida" → صَعِدَ) and a consonant-only sound key
("said", "saed" → s-d), ranked strong match → sound match → weak fuzzy guess, up to
20 results. Transliteration is never an auto-link key at intake ("man" would match
مَنْ). The matching view first lists the word's sound-alikes and look-alikes
(`confusionSuggestions`: exact sound-alikes such as سعد/صعد first, then look-alikes,
then near sound-alikes); the reading picker shows the same six. Before 2026-11-27 an
exact sound-alike (phonetic distance 0) was dropped from `find_phonetically_similar`,
so صَعِدَ was never offered for سَعِد. **Ranking for the failed word** (`rank_confusors`, 2026-12-01). When the failed word is
known (reading picker, matching view, intake), every match is scored by text and by
resemblance to the failed word: English meaning against the gloss and the word card's form
glosses and senses (whole word 1, same stem .9, shared start of 4+ letters .6, so "Grandpa"
finds جَدّ "grandfather"); Arabic/transliteration tiers strong 1, sound .8, weak fuzzy .2;
plus .6 × the best of shape, spelling and sound similarity, .15 for the same root and .1
for a studied word. Over the 47 free-text reports on prod (1 December), the intended
word came first in nearly every case where it was in the vocabulary (Grandpa → جَدّ, Donkey →
أَتَان, Vegetable → خُضار, Grant → مَنَح); a pure synonym ("go up" for صَعِدَ "to ascend")
is still not found. `GET /api/confusions/search?q=&failed_lemma_id=` uses it; the reading
picker shows its matches live while the learner types (300 ms pause, ≥2 letters; offline it
saves the text as before), and the matching view runs it on the typed text when it opens.
Auto-linking is unchanged (exact unique matches only). Original text and capture remain intact. Resolutions live only in the new teaching
link; they do not fill the legacy capture `resolved_lemma_id` consumed by sentence
selection. This prevents intake from silently changing the ongoing trial's selector. Marked notes can
still be searched and reassigned. Canonical self-pairs are refused with an
explanation; they are form-recognition problems rather than a second lexeme.

**Wrong word?** (2026-11-29) A linked pair can be corrected from the library row or the
practice card: the learner says which word is wrong and picks the right one (look-alikes
of the kept word first, then search). `POST /api/confusions/{id}/replace`
(`replace_member`) moves every report of the pair to (kept word, new word); the old pair
keeps its attempts and, with no links left, disappears from the views.

Local read-only production intake on 23 November: 80 captures, 47 selected and
33 manual entries; 54 canonical pairs, 17 ambiguous descriptions and four forgetting
notes. “Happy” and “judge” remain confirmation choices; “wheat” links directly.
These are private inputs, not committed fixtures or a production backfill.

## Teaching and session practice

The pair library prepares a contrast lesson on request. Reading also prepares a
pending pair in the background. Provider work occurs without an open database
transaction or write lock; an atomic, 30-minute generation claim prevents duplicate
paid work. A failed preparation is retryable and never serves unchecked teaching.

The lesson and the answer feedback show **letter notes** (`letter_notes`, computed on
every pair view, no provider): for each differing letter pair that an English or Norwegian
speaker hears as one sound (ح/ه, س/ص, ت/ط, د/ض, ذ/ز/ظ, ك/ق, ء/ع, …), one line with a
short description of each ("deep, breathy h" / "plain h"). Since 2026-12-01 there are no
notes for letters that differ only by dots: the learner sees them. Each word has a play button, `GET /api/confusions/{id}/audio/{lemma_id}`:
the word spoken by the free Microsoft Edge neural voice `ar-SA-ZariyahNeural` at −30% (`ar-SA-HamedNeural` at normal speed until 2026-12-04)
(`tts.free_generate_and_cache`, package `edge-tts`, no key), cached by text. It costs
nothing, so `ALIF_AUDIO_ENABLED` does not gate it (2026-11-29: the ElevenLabs quota ran
out on the day the buttons shipped). It is an unofficial use of Edge's read-aloud
service and may stop working; a failure returns 502 and the button stays silent.

Generation uses the existing completion gateway: distinction (at most two sentences, no letter
sounds or dots since 2026-12-01), an optional `origin` note (root meaning, pattern or loanword
source when it helps tell the words apart; the audit rejects a wrong or speculative one;
lessons made before 2026-12-01 have none), specific cue for
each word, and four short Arabic cloze exercises (two targets each). A second
call independently checks Arabic, meanings, distinguishing cues, ambiguity and
answer forms. One repair/re-audit is allowed. Claimed base-letter changes,
missing blanks, malformed output or failed checks prevent publication. Cloze
options can adjust final case vowels (including the orthographic accusative
tanwin alif), but cannot change lexical base letters; the audit
also checks internal lexical vowels and the lexeme. Two gloss-to-word questions
precede the clozes, giving six questions. Meaning questions use stored glosses.

Ready lessons are cached on device. A newly entered ambiguous
confusor can ask for a match at the next submission boundary, with an optional
“Match later” exit; it never interrupts a sentence. Background preparation never
opens a modal in the middle of reading.

### Spacing in reading (25 November 2026)

The first release showed every unresolved pair in every session, in three
two-question visits; one pair's lesson appeared 14 times in three days with every
answer correct. Reading now shows only pairs the server marks `due_now`, each at
most once per session, as one run. Since 2026-11-29 a run is **one question**: with
two, the first answer gave away the second (both are a choice between the same two
words). Runs go through the questions in `run_order`: answers alternate between the
two words, meaning questions first, and which word comes first varies by pair.

- A run counts when a session has a scored answer, all after the latest
  reset (a report, mixed-up mark or wrong/helped answer), and the previous wait has
  passed. Waits after clean runs: 20 hours, 3, 7, 21 and 60 days (until 2026-11-29:
  20 h, 14 d, 60 d with two questions a run); a sixth clean run retires the pair from
  reading practice. A second run on the same day earns nothing.
- Any reset returns the pair to step 0 (due, with the lesson card). Later runs skip
  the lesson and ask the next question in `run_order` (`practice_start`), so reviews
  reach the sentence exercises.
- New pairs: at most five first shown per UTC day (`NEW_PAIRS_PER_DAY`; two until 2026-11-27), newest report first. A pair counts
  as shown when its lesson is first displayed. Slots also cover lessons still being
  prepared, so lessons are generated only for pairs that will be shown. Reviews are
  not limited.
- Finishing or closing a run rests the pair on the device for 20 hours (covers offline
  use and the moment before the server sees the answers), unless it is reported again.
  Closing scores nothing.

The schedule is computed from stored attempts like the status, so undo recalculates
it. The library screen can still run all six exercises at any time; those answers
count. At a reading-sentence submission boundary, after two normal cards, a due run
may appear. It also remains visible if the boundary leads
to Today/wrap-up/session end; the next reading timer stays held. Word checks and
phrase follow-ups wait until the confusion card closes. Automatic batch rollover
also waits, preserving the owning session and pending lesson; closing practice
reconsiders the deferred check or rollover without another sentence submission.
**Misunderstood** (2026-12-03). After a wrong answer to a sentence (cloze) question the card
offers "Misunderstood": the learner misread the sentence and chose the word that fits that
reading, so it was not a mix-up. It resends the same answer with `misread: true`; the server
sets `confusion_attempts.misread` (only on a wrong answer, and only ever on, so the queued
answer and the mark may sync in either order) and `pair_progress` leaves the answer out: it
neither resets the pair nor counts as a clean run. The offline queue gives the mark its own
entry id (`<attempt id>-misread`).
Choices show no tashkeel, as in real text, unless both words then have the same spelling (جَدّ / جِدّ); after an answer they show it. Choice order varies; meanings and full
sentence translation appear only after an answer. Help records an assisted,
unsuccessful attempt rather than correct recall.

Answers are graded by the server from the stored question, not a client-supplied
correctness value. Client attempt IDs are idempotent; conflicting reuse is 409.
Offline attempts use the durable sync queue and never trigger the normal review
cache/synced event. Progress is authoritative after sync. Network failures retain
answers locally; unavailable lesson generation and confirmation expose retry.

## Separate progress

Statuses are computed from underlying reports, attempts and current review
records; undo therefore removes its evidence from the calculation.

- Active / “Still confused”: no sufficient post-report success yet.
- Partially resolved / “Improving”: at least two unaided successful question/session
  combinations covering both members, after the latest report, mixed-up member
  mark, or unsuccessful/assisted exercise.
- Resolved: at least four such successes covering both members, plus both members
  seen in **three distinct clean sentence contexts across at least two dates**,
  all more than 24 hours after the latest reset. Clean means validated protocol-v3
  reading evidence with rating 3, no causes, and the sentence's server-computed
  `reading_timing.eligible=true`. No report, legacy timing, repeated context, or
  immediate coached success can substitute for this evidence.
- A new named report, mixed-up member mark, or unsuccessful/assisted exercise
  reopens recovery. Opening a lesson alone changes no status.

These conservative thresholds are a product starting point, not a calibrated
probability of mastery. The interface separately shows exercise correct/total,
clean-context count and clean dates. FSRS is never updated by this subsystem.

## Storage and API

- `confusion_pairs`: unique canonical member IDs; immutable checked lesson;
  generation claim/state/error.
- `confusion_links`: one intake result per original capture; pair or confirmation
  candidates. Capture deletion cascades to the link so existing undo is safe.
- `confusion_attempts`: durable session/question/choice/assistance/server grade.
  `question_index=-1` denotes teaching exposure, excluded from scoring and reset
  calculations, retained for co-intervention analyses. Nonnegative indices are
  scored questions. Pair views with no remaining capture links are hidden.

Migration `a2d4f6c8b019` follows `f3b5d7e9a1c4`; no historical timing or FSRS backfill.
Pair views also carry `due_now`, `practice_step`, `practice_start`, `practice_retired`, `next_due`.
Word cards (Quick check, Missed word, Wrap-up) have a **Mixed up** button since
2026-11-27: it opens the same picker and submits the card as Missed together with the
capture (rating 1, no sentence id), so the pair enters intake like a reading capture.
A named mix-up anywhere (reading or word card) retires that miss's word cards: no Quick
check retry, no wrap-up card, no phrase follow-up, until a later miss of the word names no
mix-up (`named_mixups_since`, app `mixedUpRef`; 2026-11-27). Forgetting notes do not count.

Routes: `GET /api/confusions`, `POST /refresh`, `GET /search?q=…`,
`POST /captures/{id}/confirm`, `POST /{id}/prepare`, `POST /{id}/attempts`,
`POST /{id}/replace`, `GET /{id}/audio/{lemma_id}` (all under
`/api/confusions`). Local preview data and generated examples are private.

## Touch explanations

The side rail retains 44pt targets and hover/focus descriptions. Short names are
visible under icons. A 350ms hold shows the full legend for 2.5s and suppresses
the toggle action; it never changes a word mark or reason. Timer cleanup prevents
legends persisting after navigation.
