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

## Other voices (2026-12-05)

The learner asked for more voices. `harness.py --voice` now takes `edge:<name>`, `gemini:<voice>`
(gemini-3.8-flash-tts with a bracketed teacher tag) or `openai:<voice>` (gpt-4o-mini-tts;
`--instr teacher|exact`). Variant `asis` expects the same speech as `prod` but sends the text
without respelling, to see whether a voice needs it. Raw findings: `results/voices/`.

**Screen:** all 32 Edge Arabic voices, `prod` text, 20 holdout sentences × 2 styles, neon judge
(`screen_*.json`). Zariyah 3/40; Fatima, Amina, Noura 4; Layla, Jamal 5; Fahed 6; Hamed and the
voices that sound like him 8; Taim, Moaz and others 9; Salma, Rana, Laila, Sana, Iman, Amal, Maryam
15–16 (final vowels kept at pauses); Tunisian 22; Omani and Syrian 34–37. Shakir failed to
synthesize. The Gulf/Levant/Maghreb names are mostly MSA voices with the same faults in groups.

**All 60 holdout sentences × 2 styles (clips flagged of 120):**

| Voice | Text | neon | argon | full / no-endings (neon) |
|---|---|---|---|---|
| Edge Zariyah −30% (current) | prod | 14 | 11 | 8 / 6 |
| Edge Fatima −30% | prod | 17 | 16 | 9 / 8 |
| Edge Noura −30% | prod | 18 | 15 | 10 / 8 |
| Edge Fahed −30% (male) | prod | 18 | 23 | 8 / 10 |
| Edge Jamal −30% (male) | prod | 19 | 26 | 9 / 10 |
| OpenAI onyx, exact instructions | prod | 35 | 34 | 7 / 28 |
| OpenAI onyx, teacher instructions | prod | 39 | | 7 / 32 |
| OpenAI coral, teacher | prod | 56 | | 21 / 35 |
| Gemini TTS Charon, teacher tag | prod | 68 | | 24 / 44 |
| Gemini TTS Kore, teacher tag | prod | 96 | | 42 / 54 |
| Edge Zariyah | asis | 55 | | |
| OpenAI onyx, exact | asis | 75 | | 34 / 41 |
| Gemini Charon | asis | 76 | | |

- The respelling carries over to the other Edge voices: they land within a few clips of Zariyah.
  The male Edge voices add a glottal stop on al- in a few sentences (السُّوق، الْبَاص) that the female
  voices do not.
- The paid voices need the respelling too (onyx 75 → 35). In the full style onyx equals Zariyah
  (7 vs 8), but in the no-endings style it adds endings even where a sukun is written, and an
  instruction saying so did not stop it (32 → 28).
- Gemini TTS sometimes speaks the bracketed tag ("Slowly, and very clearly, like a patient
  teacher"), and Kore puts a glottal stop on most al- junctions.
- Conclusion: no voice beats Zariyah; Fatima and Noura are near-equal alternatives, Fahed the best
  male one. Paid voices cost money and do worse.

Sample clips (six sentences in the six finalists) for choosing by ear:
https://arabic-sound-joins.pages.dev/voices/ (deployed into the phonology site's project because
the Cloudflare account has reached its Pages project limit).

## ElevenLabs voices (2026-12-05, evening)

Same 60 unseen sentences × 2 styles, `prod` voice text, speed 0.7, judged by gemini-4-neon / gemini-4-argon (clips flagged of 120; full / no-endings split from neon):

| Voice · model | neon | argon | full | no endings |
|---|---|---|---|---|
| Arabic Knight PVC · `eleven_multilingual_v2` | 10 | 11 | 4 | 6 |
| Zariyah (Edge, current) | 14 | 11 | | |
| Podcaster clone (RootsOfKnowledge IVC v2) · `eleven_multilingual_v2` | 16 | 18 | 9 | 7 |
| Podcaster clone · `eleven_v4` | 23 | 25 | 2 | 21 |
| Arabic Knight · `eleven_v4` | 30 | 29 | 7 | 23 |
| Either voice · `eleven_v3` | 38–43 | 38–40 | 11–15 | 24–28 |

- v4 is the most accurate model in the full style but adds case endings where the text has sukun, so it fails the no-endings style; v3 is worse in both.
- Consonants (`results/voices/consonants_eleven_2026-12-05.json`): no non-standard consonant in Arabic Knight v2 or the podcaster clone; Zariyah was flagged by both judges for ظ (as [zˤ]/[dˤ]) in انتظرني and ذ as [z] in لماذا, both accepted Hijazi/Egyptian realisations but not the textbook sound.
- The RootsOfKnowledge PVC (`zZplJlGYgfVjN9bBzAWS`) was never fine-tuned (stuck at verification): the API refuses it. The server key is TTS-only (no `voices_read`, `user_read`, `models_read`).
- `harness.py --voice eleven:<voice_id>/<model_id>` (needs `ELEVENLABS_API_KEY`; run on the server from a copy in /tmp). Samples on https://arabic-sound-joins.pages.dev/voices/.
