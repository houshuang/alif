# What the Easy Listening voice actually says (2026-12-04)

Easy Listening plays sentences with the free Edge voice ar-SA-ZariyahNeural. A blind check
found that it often says something other than the vowelled text the learner reads: ة as -at
where a pause needs -a(h), a glottal stop on al- that should be silent, extra vowels after a
final shadda, جِدًّا as "jidannā". The fix is `backend/app/services/arabic_voice.py`, which
respells the text sent to the voice (the screen still shows the stored text).

## Method

- `items.json`: 60 random live `listening_items` (prod, 2026-12-04).
- `harness.py VARIANT`: each sentence in both styles (`full`, `spoken` = no endings) → Edge clip
  → gemini-4-neon in batches of 15 clips, asked to list every place a learner would notice the
  audio differing from the text it gets (final vowels, ة, waṣl glottal stop, helping vowel,
  shadda, sun letter, wrong word, boundary). `--repeat 2` showed the judge is stable (89 vs 88).
- `variants.py`: the text variants. `tx.py FILE`: single-clip transcription of candidate
  spellings (`t1`–`t4.txt`), each judged twice.
- `results/`: raw findings per variant and rate.

## Results (clips flagged of 120)

| Variant | −30% | 0% |
|---|---|---|
| `current`: stored text; spoken style with ةْ and sukun endings | 89 | 86 |
| `v1`: pausal last word, ة→هْ, shadda+sukun, tanwīn after alif, keep vowel before al- | 27 | |
| `v1_noliaison` (spoken only, of 60) | 33 | |
| `v2`: v1 + words joined across al- junctions | 46 | |
| `v3`: v1 + bare pausal al- word, -ka/-ki and final-shadda endings kept | 26 | |
| `v4` = `final`: v3 + spoken style keeps endings on al- words mid-sentence | 25 | 24 |

In `final`, about 18 of the flags are the voice pausing on its own (mid-sentence breaks,
final hamza words) or shortening -iyyu to -ī; about 6 are real faults (mostly بِجَانِبِ الْبَاب
heard as bijānib ʾal-bāb, which no spelling fixed). In `current` about 66 were real faults.

## What the single-clip tests showed

- A sukun on an al- word makes the voice restart it with ʾal- (irtafaʿa ʾath-thaman). The same
  word with no final mark is said in pause, with the junction intact.
- ةْ is read -at; هْ gives -ah. A bare final shadda is read with -a; shadda+sukun is not.
- جِدًّا → "jidannā"; جِدّاً → jiddan.
- Dropping the alif of al- (عَنِ طَّرِيقْ) or joining words (أَخَذَطَّبِيبْ) fixes a single junction,
  but across real sentences joined words lose syllables (al-mudīra → al-mīra) and a lone al-
  without alif is read "la-". ٱ (alef wasla) is read "la-" for moon letters and loses the
  doubling for sun letters. None of these is used.
- So the no-endings style keeps the ending on al- words and on the word before al-: the voice
  cannot drop them without breaking the junction, and fluent speakers link into al- anyway.

## Validation (same day)

The rules were tuned on `items.json`, so they were checked on 60 other live sentences
(`holdout.json`) and with a second judge, gemini-4-argon (`harness.py ... --items holdout.json
--model gemini-4-argon`). `old` is the text before PR #404.

| Text | holdout, neon | holdout, argon |
|---|---|---|
| `old` | 88 | 88 |
| new (after review fixes) | 15 | 14 |

Hear first plays reading-review sentences through the same voice; 60 of those (`reading.json`,
full style only) went from 57/60 flagged by both judges to 22–24 (neon) and 16 (argon). What is
left there: glottal stops on waṣl verbs and verbal nouns mid-sentence (اخْتَارَ, اجْتِمَاعاً), a few
single garbled words (عَمّ as ʿām), and natural pauses.

Claude Fable reviewed the rules and code. Fixed from that review: ة in X of Y now -at (ةْ,
سَيَّارَةُ أَخِي), not -ah; -āt plurals no longer kept as if they were verb endings; -tu after ī
(نَسِيتُ) and the feminine plural -na keep their vowel; ًى → َى (مَقْهًى was read maqhan); consonantal
و/ي and هُوَ/هِيَ left as written (حُلْوْ was read ḥulū); وَالِدٌ no longer taken for وَ + al-; leading
punctuation and detached pause marks handled. Not changed, because the voice says these pausally
whatever the spelling (`t6.txt`): a sentence-final -tu or -ki (ذَهَبْتُ. → dhahabt, عَلَيْكِ. → ʿalayk).

The `spoken` style is therefore "no endings except on definite words and before al-", not every
ending dropped. Re-run this harness after changing the voice or the rules.
