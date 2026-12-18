# Spec: identify shortened weak verbs correctly, and keep word identification from regressing

Status: proposal, 18 December 2026. Nothing in this document is implemented or deployed.
Measurements are read-only runs against production on the same day.

## 1. Problem

Alif decides which dictionary word each token of a text is. For weak verbs in their shortened
forms it often decides wrongly: تَنْسَ ("forget", after لا) is read as تِنِس "tennis", يَقُلْ as
قَلَّ "to be few", يَمْشِ as مَشَّ "to suck marrow".

These forms matter to the learner. Shortened weak verbs after لم / لا are the largest verb
pattern the learner misses while knowing the verb, and Alif is meant to write sentences that
practise them. It cannot do that, or count a correct reading, while it misreads the form.

"Shortened form" in this document means the jussive and the command form of a verb whose root
has a weak letter: the final weak letter drops (يَنْسَى → لم يَنْسَ) or the middle long vowel
shortens (يَقُولُ → لم يَقُلْ, command قُلْ).

## 2. Measurements

### 2.1 Forty-five shortened forms through the resolver

Script: `trace_forms.py`. Each form was resolved with its vowel marks, in the default mode.

| Result | Count | Examples |
|---|---|---|
| Right, from a stored form | 18 | يَكُنْ, يَجِدْ, قُمْ, خُذْ |
| Right, but only as a CAMeL guess | 10 | يَأْتِ, يَنْتَهِ, يَشْتَرِ, يُعْطِ, يَسْتَطِعْ |
| Wrong | 17 | تَنْسَ, أَرْضَ, تَبْكِ, يَقُلْ, يَنَمْ, يَعُدْ, يَبْقَ, يَمْشِ, يَجْرِ, يُرِدْ, يَخَفْ, يَقُمْ, يَزُرْ, يَمُتْ, زُرْ, كُلْ |

Snap, pre-read, the textbook scan and story import treat a CAMeL guess as no match
(`strict_fallback=True`), so for them 27 of the 45 fail: 17 show a wrong word and 10 offer a
known verb as a new word.

Fourteen look-alikes where the other word is right (تِنِس, يَقِلُّ, أَعَدَّ, حَلَّ, أَرْضٌ) all resolve
correctly today except أَقَلَّ. A fix must not lose these.

The script prints a score that under-counts: it compares headwords after a normalization that
keeps ى, so verbs ending in ى show as wrong. The table above is corrected by hand. The test set
in section 5.6 replaces it.

### 2.2 The same spellings in verified sentence words

Script: `replay_stored_links.py`. It builds the missing short spellings for all 1,206 verbs
that have a stored present, then looks them up in the 255,994 words of verified sentences and
compares with the stored link.

| Spelling today | Position | Stored as the verb | Stored as another word |
|---|---|---|---|
| Unclaimed, 3+ letters | after لم / لا | 228 | 30 |
| Unclaimed, 3+ letters | elsewhere | 7 | 6 |
| Held by another word, 3+ letters | after لم / لا | 59 | 161 |
| Held by another word, 3+ letters | elsewhere | 68 | 2,366 |
| Held by another word, 2 letters | after لم / لا | 0 | 74 |
| Held by another word, 2 letters | elsewhere | 23 | 5,250 |

Reading the rows:

- **Unclaimed spellings are safe to give to the verb.** The 36 "another word" tokens are stored
  errors (يَبْقَ on بَقّ "bug", يَمُتْ on أُمّ "mother", يَكْتَفِ on كَتِف "shoulder") or words the
  dictionary has no form for.
- **A held spelling must stay with its holder by default.** Elsewhere in a sentence the holder
  is right 2,366 times against 68 (نَحْنُ, نَحْوَ, أَعَدَّ). The verb may only win on evidence.
- **The position after لم / لا is evidence, not proof.** Of the 161, 46 are يَجِدْ-type tokens
  correctly stored as وَجَدَ (the candidate أَجَادَ has يُجِدْ, a different first vowel) and at
  least 36 are stored errors (يَعُدْ on وَعَدَ "promise" 21, يَدْرِ on دَرَّ 8, يَقُلْ on قَلِيل 7);
  the rest were not read one by one. Vowel marks must be weighed before position.
- **Two-letter spellings belong to function words** (مِنْ, عَنْ, قَدْ: 5,250 tokens). After لا,
  71 of the 74 are لا بُدَّ, a noun: لا does not prove a verb follows.
- **Stored links hold these errors too.** The handoff's "27 of 28 plausible" covered only
  three-letter Form I verbs. The mapping check does not repair everything.

### 2.3 How many spellings are involved

About 1,060 distinct short spellings across the 1,206 verbs. Roughly 730 are unclaimed, 270 are
held by another word, and 170 already resolve to the right verb. Many holders are rare imported
words that block frequent verbs: مَشَّ, زَرَّ "to encroach", دَمَّ "to smear", جُبّ "cistern".

## 3. Diagnosis

1. **The right verb is never a candidate.** The lookup keeps one owner per spelling and a list
   of rivals (`LemmaLookupDict.collisions`). All choosing logic in
   `_choose_collision_candidate()` (hamza, vowel marks, clitics) works on that list. قَالَ is
   not registered for يقل, so the comparison that would separate يَقُلْ from يَقِلُّ never runs.
   The trace shows it: تَنْسَ returns tennis with zero alternatives.
2. **The forms exist in the code but are kept out of the lookup.** `_final_weak_verb_forms()`
   builds لم يَرْمِ-type forms for the target check only (`target_inflection_forms`). This was
   deliberate on 18 November 2026: generated spellings had been taking over real words
   (الفحين captured فحين).
3. **Middle-weak verbs have no generator at all.** يَقُلْ, يَنَمْ, يَقُمْ and the commands قُلْ, نَمْ
   resolve only when enrichment happened to store them.
4. **Generated forms have no vowels.** `_generate_verb_conjugations()` works on bare spellings.
   Even as a rival, a form without vowels gives the vowel comparison nothing to compare.
5. **The resolver sees one token.** أَرْضَ "be pleased" and أَرْضَ "ground" are identical; only
   the preceding لم decides. `map_tokens_to_lemmas()` has the sentence but passes one token.
6. **Nothing reports the errors.** The mapping check corrects links after the fact and logs each
   correction (`mapping_corrections_*.jsonl`: 148 corrections in the 8 days of logs present).
   No script reads that log, so a family of errors stays invisible until the learner meets it.

## 4. Goals and limits

Goals:

- A shortened weak verb resolves to its verb when its vowels or its position say so.
- When nothing decides, the resolver reports a tie with both words, never a confident guess.
- No look-alike that is right today becomes wrong.
- A later change to the resolver cannot undo this unnoticed.

Outside this spec: doubled and hamzated verbs beyond what falls out of the same generator;
two-letter commands that are also function words (كُلْ "eat" against كُلّ "all"); the dictionary
entries and the sentence supply in the handoff's items 4 to 6, which follow separately.

Unchanged: the Hard Invariants on running-text mapping, exact aliases, `apply_corrections()`,
the gloss gate and lemma creation; the `same_lemma` rejection; the function-word path; the
running `verb_phrase_forms_v1` trial.

## 5. Proposed design

### 5.1 Generate shortened forms with their vowels

A new function builds the forms from the stored, vocalized present (all 1,206 are vocalized):

| Verb type | Recognized by | Built |
|---|---|---|
| Final-weak | present ends in ي / و / ى | يَنْسَى → يَنْسَ, يَمْشِي → يَمْشِ, يَدْعُو → يَدْعُ, for the four prefixes |
| Middle-weak | long vowel before the last letter, past with ا in that place | يَقُولُ → يَقُلْ, يَنَامُ → يَنَمْ, يُرِيدُ → يُرِدْ, for the four prefixes; command قُلْ |

The existing bare generator for final-weak verbs becomes a view of this one, so the target check
and the lookup cannot drift apart.

### 5.2 Register them as candidates, never as takeovers

- **Unclaimed spelling, 3+ letters:** the verb registers it at the existing `generated` rank.
- **Spelling held by another word:** the verb joins the rival list. The holder keeps the
  spelling unless evidence removes it. This is what the 18 November decision protects, and it
  stays protected.
- **Two-letter spellings:** rival only, never an owner, and never against a function word.
- The vocalized form is added to `lemma_vocalized` under a `present_…` kind, so the existing
  rule "a present form also describes the other prefixes" applies to it.

### 5.3 Evidence, in order

The chooser keeps its three steps and gains a fourth. A step only removes candidates while one
survives.

1. Hamza (unchanged).
2. Vowel marks (unchanged logic, now with the shortened forms to compare against). يَقُلْ fits
   قَالَ and contradicts يَقِلُّ; يَجِدْ fits وَجَدَ and contradicts يُجِدْ.
3. Clitics and ending (unchanged).
4. **Preceding word (new).** `لم` and `لمّا` are followed only by a verb: they remove non-verb
   candidates and support a verb whose shortened form is the spelling. `لا` only supports; it
   removes nothing, because of لا بُدَّ and لا شَيْءَ.

Vowels come before position, so لم cannot give يَجِدْ to أَجَادَ.

`lookup_lemma_id()` and `lookup_lemma()` take an optional `preceding` argument.
`map_tokens_to_lemmas()`, `discover_words_in_text`, the textbook scan and story import pass the
previous token. A caller with one bare token gets steps 1 to 3.

### 5.4 When nothing decides

An unvocalized يقل after an unknown word stays a tie between قَلَّ and قَالَ
(`homograph_tie`, both in `tied_lemma_ids`). The unchecked callers already hand ties to their
sense check, which picks an existing word. No new mechanism is needed.

### 5.5 Stored links

After the resolver change, re-resolve stored words. `lemma_remap.py` today moves only nouns and
adjectives and skips ties. Extend it to verbs under the same rules: the resolver must be sure,
the surface must spell the new verb's form, and the Claude Opus judge must confirm in context.
Backup, dry run, then apply; review history is not rewritten.

### 5.6 Keeping it right

- **Test set in the suite.** Extend `tests/fixtures/resolver_collisions_2026_11_18.json` with
  real tokens and their preceding word: shortened forms, look-alikes, with and without vowels.
  The two error directions are scored separately and both are asserted.
- **Weekly corrections report.** A script replays the mapping check's logged corrections, Snap
  sense-check reroutes and "Wrong word?" swaps against the current resolver and groups what
  still fails by pattern. A group that persists becomes test rows. Log retention must be
  checked first: only 8 days were present.
- **Generator checked against CAMeL.** For each generated form, CAMeL's analyses should include
  the same verb. Disagreements are listed for review. This finds bad stored forms, such as
  وَجَدَ, whose stored present is the passive يُوجَدُ.
- **Rollback.** One environment flag (`ALIF_SHORT_VERB_FORMS=0`) restores today's lookup.

## 6. Alternatives considered

| Alternative | For | Against | Verdict |
|---|---|---|---|
| Register the short spellings as plain keys | Smallest change | Takes over 270 held spellings, wrong 2,366 to 68 outside لم / لا; reverses 18 November | Rejected |
| Have enrichment store jussive and command forms | Vocalized, per-verb, reviewable | 1,206 model calls; stored forms rank above generated ones, so more takeovers; new verbs lack them until enriched | Rejected as the main route; useful to spot-check the generator |
| Use CAMeL's analyses as the candidate list | Covers every pattern at once | Its top choice was wrong on 57% of its matches on book pages; it does not know which rival the dictionary holds | Used as a check (5.6), not as the source |
| Let an LLM judge every token for unchecked callers | Handles any ambiguity | Slow and costly in Snap; hides resolver errors as the mapping check does now | Rejected; the judge stays for ties only |
| Prefer the more frequent word on a tie | Fixes مَشَّ against مَشَى without context | Measured on 18 November and not shipped: rivals shared a rank. Here ranks differ, so it is untested, not disproved | Measure separately, after this |

## 7. Tradeoffs and risks

- **More ties, more judge calls.** Every held spelling gains a rival, so unvocalized text shows
  more ties to the sense checks. Vocalized app sentences are mostly decided by step 2. The
  replay must report the count of tied tokens before and after.
- **Unclaimed spellings can catch unknown words.** Verified sentences show this as rare (13
  tokens outside لم / لا), but they contain few words the dictionary lacks. The 188 book-page
  rows of the November fixture and stored Snap contexts are the test for this.
- **Vowel comparison changes for other spellings.** Adding forms to `lemma_vocalized` can alter
  verdicts elsewhere, since the longest stored spelling that lines up decides. The full replay
  covers this.
- **Sentence generation is affected.** `map_tokens_to_lemmas()` will propose different links
  to the mapping check. That is the intent, and the check still runs.
- **Position evidence is only as good as the tokenizer's previous token.** Punctuation or a
  particle with a clitic (وَلَمْ, فَلَا) must be normalized the same way everywhere.

## 8. Acceptance

- Test set: shortened forms improve from today's recorded score; no look-alike row changes.
- Replay over the 255,994 verified words: every surface that changes word is listed, and the
  moves away from the stored link are read one by one, as on 18 November.
- November book-page fixture: none of the 138 right rows changes.
- تنسَ and تقلْ open the right verb in Snap and pre-read.
- `docs/nlp-pipeline.md` and an experiment-log entry describe the change before it is deployed.

## 9. Order of work

1. Test set and replay harness; record today's score. No behaviour change.
2. Vocalized generator, registration and the preceding-word step, behind the flag.
3. Callers pass the preceding token.
4. Replay, read the moves, adjust; then ask before deploying.
5. Stored links: verbs in `lemma_remap.py`, with backup and dry run.
6. Corrections report and the CAMeL check.

## 10. Open questions

- Does the Snap tap (`POST /lookup`) receive the sentence, or only the tapped word?
- Should `لا` remove non-verb candidates when the token carries a sukun or a short final vowel?
- How long are `mapping_corrections_*.jsonl` files kept on the server?
