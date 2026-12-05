# Listening Ladder (2026-12-04)

Pure listening practice on short sentences made of words the learner already knows well, kept in
the zone of proximal development: easy enough that most sentences are understood by ear, harder
step by step. Requested by the learner after Hear first showed that understanding by ear is a larger
step than expected, and a gateway to longer texts. He asked to start easy and expand quickly
rather than start too hard.

## Why a separate lane

The old Listening Mode draws on the reading stock, which is built around due and acquiring words:
on 2026-12-04 a listening session was 35 sentences of mostly 8–10 words with hard due words, and only
23 of 1,960 active sentences consisted entirely of words with FSRS stability ≥30 days. The ladder
has its own sentences (`listening_items`), written for the purpose.

## Scheduling

None. A word missed by ear that is known in print is a listening gap, not forgetting; feeding it to
FSRS would push well-known words back into review. The lane keeps its own records
(`listening_reviews`, `listening_state`) like Dialect Lines. It never writes lemmas, ULK, FSRS,
acquisition or `sentence_words`.

## Material

`scripts/generate_listening_sentences.py` asks the Claude CLI for fully vowelled sentences of given
lengths using only (a) words with stability ≥30 days, plus (b) a few words with stability 7–30 days
for difficulty spread, plus function words and a few common names. Every token is checked with the
walk-episode `Verifier` (surface-aware resolver, canonical resolution); a sentence with any token
outside the allowed set is dropped. Sentences then go through the sentence quality judge
(`review_sentences_quality`; language errors only). Audio is the free Edge voice (Zariyah) at the
presentation rate, cached by text and rate.

## Difficulty

Every item stores static features (`features_json`, version 1):

| Feature | Meaning |
|---|---|
| `n_words` | Arabic tokens |
| `n_syllables` | short-vowel and tanwin marks plus dagger alif: one per syllable nucleus |
| `n_content` | tokens that are not function words or names |
| `n_form_changes` | content tokens whose bare surface (without clitics and al-) differs from the lemma: conjugation, plural, feminine |
| `n_clitics` | attached prefixes (و ف ب ل ك) and pronoun suffixes |
| `n_wasl` | hamzat al-waṣl junctions after a vowel (the "il-/ul-" the learner noticed) |
| `n_sun` | al- before a sun letter (assimilation) |
| `n_pauses` | commas and other internal pauses |

and live features computed at selection: `n_weak` (content words with stability below 60 days),
`n_new` (below 30 days), `times_heard` (earlier plays of this item), and `rate` (Edge speech rate,
−30% to 0%).

Difficulty is a logit: `d = w · features + b`. Version-1 weights are hand-set (`DIFFICULTY_WEIGHTS`
in `app/services/listening_ladder.py`). Every review stores the feature vector, rate, predicted
probability and outcome, so the weights can be refitted by logistic regression once there are a few
hundred reviews.

## Ability and selection

The learner's level is one number, `theta`, on the same scale: P(understood by ear) =
sigmoid(theta − d). After each card theta moves by `k · (y − p)` (Elo-style), with y = 1 for
understood by ear, 0.5 for partly, 0 otherwise. `k` starts high (fast expansion while the level is
found) and falls with experience. Each card is the item × rate pair whose difficulty is closest to
the target `theta − logit(0.8)`, so about 80% are understood by ear; the slower rate wins ties, and
items heard in the last two days are skipped while others exist. Theta starts low, so the first
cards are the easiest sentences.

## Variety

Each group of five cards has three at the 80% target, one easier check (92%) and one harder
stretch (60%), in that slot order (`SLOT_TARGETS`). The spread covers the success curve, so the
readout can test whether the difficulty model holds away from the target and whether 80% is the
right target. Every review stores `predicted_p`. Generated lengths spread from two words below the
current level to four above.

## Two speech styles

Cards alternate per item and hearing between `full` (every case ending, as in news reading and
audiobooks) and `spoken` (content words lose their final case vowel and tanwin, keeping -an
adverbs/accusatives; particles unchanged — as in MSA interviews, talk shows and podcasts). The
`spoken` feature has weight 0 until the refit says whether it is easier (fewer syllables) or harder
(unfamiliar). Connected-speech junctions occur in both styles.

## Supply

The 3-hourly material cron runs the generator with `--if-used-days 3 --if-below 40 --count 80`:
nothing is written unless a card was answered in the last three days and fewer than 40 unheard
sentences sit near the level.

## Outcomes

- **By ear:** "Understood" without seeing anything (`ear`), or "Had it" after checking the Arabic or the translation (`ear_checked`; the learner decides whether the check confirmed what he heard; changed 2026-12-04 after first use).
- **Partly** (`partial`, score 0.5).
- **Missed** (`none`).
- **Too hard even to read** (`too_hard`): not understood even with the Arabic shown. The sentence is retired and the level is not updated, because the failure is not about listening. "Had it" is reserved for understanding by ear.

Missed words can be tapped once the Arabic is shown; they open the reading word card and are stored per review.

**Voice** (2026-12-05, evening): the learner preferred Arabic Knight on Eleven v4 by ear, and all Easy Listening audio uses it while `ALIF_LISTENING_VOICE=eleven_v4`, with the free voice when credits run out. v4 adds endings in the no-endings style (21–23 of 60 clips flagged against 2–7 in the full style; `voice-text/README.md`), which the learner accepted for now.

**Odd sound** (2026-12-05): once the Arabic is shown, the learner can flag a clip whose pronunciation seemed wrong. The flag goes with the answer (`listening_reviews.odd_sound`) and changes nothing else. `backend/scripts/check_odd_sounds.py` rebuilds each flagged clip, voices the same text with a second Edge voice (Fatima) for reference, and asks two Gemini judges to sort every departure from standard MSA into a known *variant* (for example Hijazi [zˤ] for ظ) or an *error*. The verdict is `error` only when both judges hear one. It is stored in `odd_sound_check_json`. The first two cases (انتظرني heard as "intighar", غاضب as "whadib") were checked by hand the same day. Two decoy clips that really did say ɣ and w were caught by both judges. Neither judge heard ɣ or w in the real clips. In an A/B against z and ḍ, all four answers put Zariyah's ظ closest to a clean [ðˤ] reference: three heard [ðˤ] and one heard [zˤ]. One judge called the غ in غاضب "lightly articulated".

## Readouts

- Share understood by ear per difficulty band and over time (target ≈ 80%).
- Theta over time: the learner's listening level.
- Refit: logistic regression of by-ear outcomes on the stored features; compare log-loss with v1.
