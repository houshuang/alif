# Spec: identify shortened weak verbs correctly, and keep word identification from regressing

Status: proposal, second version, 18 December 2026. Nothing here is implemented or deployed.
Measurements are read-only runs against production on the same day.

The first version was reviewed twice against the code. Both reviews accepted the diagnosis and
rejected parts of the design; their findings were checked against the code and hold. Section 11
lists what changed and why.

## 1. Problem

Alif decides which dictionary word each token of a text is. For weak verbs in their shortened
forms it often decides wrongly: تَنْسَ ("forget", after لا) is read as تِنِس "tennis", يَقُلْ as
قَلَّ "to be few", يَمْشِ as مَشَّ "to suck marrow".

Shortened weak verbs after لم / لا are the largest verb pattern the learner misses while
knowing the verb. Alif is meant to write sentences that practise them and to count a correct
reading. It can do neither while it misreads the form.

"Shortened form" here means the jussive of a verb whose root has a weak letter: the final weak
letter drops (يَنْسَى → لم يَنْسَ) or the middle long vowel shortens (يَقُولُ → لم يَقُلْ).
Commands are treated separately in section 5.1.

## 2. What is known, and how firmly

### 2.1 Forty-five forms through the resolver (`trace_forms.py`)

Each form was resolved with its vowel marks, in the default mode.

| Result | Count | Examples |
|---|---|---|
| Right, from a stored form | 18 | يَكُنْ, يَجِدْ, قُمْ, خُذْ |
| Right, but only as a CAMeL guess | 10 | يَأْتِ, يَنْتَهِ, يَشْتَرِ, يُعْطِ, يَسْتَطِعْ |
| Wrong | 17 | تَنْسَ, أَرْضَ, تَبْكِ, يَقُلْ, يَنَمْ, يَعُدْ, يَبْقَ, يَمْشِ, يَجْرِ, يُرِدْ, يَخَفْ, يَقُمْ, يَزُرْ, يَمُتْ, زُرْ, كُلْ |

Limits of this table:

- **It is a challenge set, not a metric.** It mixes final-weak and middle-weak jussives,
  initial-weak verbs, commands, forms already stored, and كُلْ, which is out of scope.
- **Its scoring is by headword string**, corrected by hand for verbs ending in ى. It cannot tell
  two entries with one spelling apart, and it counts a right answer inside a tie as right.
- **What each caller shows was not measured.** The textbook scan and story import drop a CAMeL
  guess. Snap and pre-read keep it, flagged, for their sense check. The first version's "27 of
  45 fail for unchecked callers" is therefore withdrawn.
- **The look-alikes are all right today.** The first version reported أَقَلَّ as failing. That was
  a scoring error: there is no separate entry أَقَلّ, and the token correctly resolves to
  قَلِيل, which stores it as its comparative.

### 2.2 The same spellings in verified sentence words (`replay_stored_links.py`)

The script builds short spellings for the 1,206 verbs with a stored present and looks them up
in the 255,994 words of verified sentences, comparing with the stored link.

| Spelling today | Position | Stored as the verb | Stored as another word |
|---|---|---|---|
| No lookup key, 3+ letters | after لم / لا | 228 | 30 |
| No lookup key, 3+ letters | elsewhere | 7 | 6 |
| Key held by another word, 3+ letters | after لم / لا | 59 | 161 |
| Key held by another word, 3+ letters | elsewhere | 68 | 2,366 |
| Key held by another word, 2 letters | after لم / لا | 0 | 74 |
| Key held by another word, 2 letters | elsewhere | 23 | 5,250 |

What this supports:

- **A held spelling must stay with its holder by default.** Elsewhere in a sentence the holder
  is right 2,366 times against 68 (نَحْنُ, نَحْوَ, أَعَدَّ).
- **The short forms occur almost only after the particles.** Of the 271 tokens with no key, 258
  follow لم / لا. This favours a solution that uses position.
- **Position is evidence, not proof.** After لم / لا, 46 tokens are يَجِدْ-type, correctly stored
  as وَجَدَ, where the generator also offers أَجَادَ (يُجِدْ, another first vowel). After لا, 71 of
  the 74 two-letter tokens are لا بُدَّ, a noun.
- **Stored links hold these errors too:** يَعُدْ on وَعَدَ "promise" 21, يَدْرِ on دَرَّ 8, يَقُلْ on
  قَلِيل 7, يَبْقَ on بَقّ "bug" 9. The handoff's "27 of 28 plausible" was too narrow.

What it does not support:

- **"No lookup key" is not "safe to assign".** A token with no exact key may already resolve
  correctly through clitic stripping, the article layer or CAMeL, or correctly stay unresolved.
  The resolver returns an exact match before it tries those layers, so a new key can take over
  a good answer. The script compared dictionary keys with stored links; it did not compare the
  resolver's answers before and after. The first version's claim is withdrawn.
- **The particles were pooled.** لم, لمّا, لا and their و/ف variants were one bucket, and bare
  لما also matches لِمَا "for what".
- **The corpus is selected.** Verified app sentences over-represent the grammar Alif generates
  and contain few words the dictionary lacks.
- **The spelling census is inflated.** The script's command rule is valid only for Form I and
  produced forms that do not exist (رد for أَرَادَ, جب for أَجَابَ, ستطع for اِسْتَطَاعَ). The counts
  also mix units: 1,059 distinct spellings, but about 1,170 verb-spelling pairs, because several
  verbs can share one short spelling. No census figure from the first version should be reused.

## 3. Diagnosis

1. **The right verb is never a candidate.** The lookup keeps one owner per spelling and a list
   of rivals. All choosing logic in `_choose_collision_candidate()` works on that list. قَالَ is
   not registered for يقل, so nothing compares يَقُلْ with يَقِلُّ. تَنْسَ returns tennis with zero
   alternatives.
2. **Final-weak short forms exist in the code but only for the target check**
   (`_final_weak_verb_forms()` → `target_inflection_forms`). This was deliberate on 18 November
   2026, after a generated spelling took over a real word (الفحين captured فحين).
3. **Middle-weak short forms are not generated anywhere**, also not for the target check. A
   sentence written to practise لَمْ يَقُلْ for قَالَ can fail target detection today.
4. **Generated forms carry no vowels**, so even as rivals they give the vowel comparison nothing.
5. **The resolver sees one token.** أَرْضَ "be pleased" and أَرْضَ "ground" are identical.
6. **No report groups resolver errors by pattern.** The mapping check logs each correction
   (`mapping_corrections_*.jsonl`). `scripts/missing_lemma_candidates.py` reads the log to find
   missing words, but nothing replays it against the resolver.

## 4. Goals and limits

Goals:

- A shortened weak verb resolves to its verb when its vowels or a reliable preceding particle
  say so.
- When the evidence is weaker, the verb is offered beside the current answer as an explicit
  ambiguity, so the existing sense checks can choose.
- No identification that is right today becomes wrong, and no unresolved unknown word becomes a
  confident verb.
- A later resolver change cannot undo this unnoticed.

Outside this spec:

- **Rewriting stored links.** It needs its own proposal (section 8).
- **Generated commands.** Stored commands are used as they are (section 5.1).
- **Two-letter commands that are function words** (كُلْ "eat" against كُلّ "all").
- **Doubled verbs, and hollow verbs ending in hamza** (جَاءَ, شَاءَ), in the first release.
- **The handoff's items 4 to 6:** sentence supply, wrong dictionary entries, proofreading.

Unchanged: the Hard Invariants on running-text mapping, exact aliases, `apply_corrections()`,
the gloss gate and lemma creation; the `same_lemma` rejection; the function-word path; the
running `verb_phrase_forms_v1` trial.

## 5. Proposed design

The principle is to separate offering a candidate from choosing it. Shortened forms go into a
side index of analyses. They are not lookup keys, so no spelling changes owner and no token
gains a confident match merely because a form was generated.

### 5.1 The generator

Each analysis holds the verb's id, the vocalized spelling, the grammatical form (`jussive`),
and the rule that built it. Families are separate functions with their own tests, enabled one
at a time.

| Family | Built from | Example | First release |
|---|---|---|---|
| Final-weak jussive | vocalized present ending in ي / و / ى, any verb form, four prefixes | يَنْسَى → يَنْسَ, يُعْطِي → يُعْطِ, يَرَى → يَرَ | yes |
| Middle-weak jussive | vocalized present with a long vowel before the last letter, any verb form, four prefixes | يَقُولُ → يَقُلْ, يُرِيدُ → يُرِدْ, يَسْتَطِيعُ → يَسْتَطِعْ | yes |
| Middle-weak with final hamza | the hamza moves to a new seat | يَجِيءُ → يَجِئْ, يَشَاءُ → يَشَأْ | later |
| Commands | not generated; the stored `imperative` is already a lookup form | قُلْ, اِمْشِ, أَرِدْ | audit only |

Rules:

- **Write the vowel out.** When a long vowel is removed, put its short vowel on the preceding
  consonant (و → ُ, ي → ِ, ا / ى → َ), even if the stored present omitted it.
- **Skip a verb the rule does not fit**, and list it: a last letter with shadda (حَاجَّ / يُحَاجُّ
  looks middle-weak and is not), or a stored present whose prefix vowel does not match the
  verb's form (وَجَدَ stores the passive يُوجَدُ).
- **Allow three-letter presents** (يَرَى, يَعِي), which the present helper excludes.
- **Commands stay with enrichment.** Deriving them mechanically is right only for Form I and
  produced real look-alike words for Forms IV to X. A stored command that is missing or wrong
  (زُرْ did not resolve) is an enrichment repair, found by the audit below.

**Audit before anything is used.** For every generated analysis, CAMeL's analyses of that
spelling should include the same verb as a jussive. Disagreements are read before the family is
enabled. Agreement shows the form exists, not that it is the right reading in a sentence.

The existing `_final_weak_verb_forms()` is left as it is: it also supplies past and plural forms
(رَمَتْ, رَمَوْا, يَرْمُونَ) that the target check needs. Middle-weak jussives are added to
`verb_target_inflections()`, so a sentence targeting قَالَ with لَمْ يَقُلْ finds its target.

### 5.2 When an analysis is offered

An analysis is considered for a token only if the token's letters match it and its written
marks do not contradict it. It is then offered only with positive evidence:

| Evidence | Strength |
|---|---|
| The token's marks agree with the analysis, including its ending (5.3) | strong |
| Preceded by لَمْ, وَلَمْ, فَلَمْ, أَلَمْ, أَوَلَمْ, أَفَلَمْ | strong |
| Preceded by لَا, وَلَا, فَلَا | weak |
| Preceded by vocalized لَمَّا | weak |
| Preceded by bare لما | none: it may be لِمَا |
| None of these | not offered; today's behaviour |

A bare نحو in mid-sentence therefore never meets its verb, and the 2,366 tokens that are right
today are untouched.

### 5.3 Comparing marks

The general rule that skips the last letter's vowel stays. Jussive analyses get their own
ending rule, because their ending is part of the form:

- **Final-weak:** the last letter's short vowel is the remnant of the dropped letter and is
  compared (تَنْسَ fatha, يَمْشِ kasra, يَدْعُ damma). A sukun there says nothing.
- **Middle-weak:** a sukun on the last letter agrees; a shadda or tanwin contradicts; a kasra
  says nothing (it may join to the next word: لَمْ يَكُنِ); no mark says nothing.

Each candidate gets one of three results: agrees, contradicts, or silent. A candidate with a
contradiction is removed only when another candidate agrees, as today. Tests cover fully
vocalized, partly vocalized (تنسَ, تقلْ) and bare input for each family.

### 5.4 Choosing

| Situation | Result |
|---|---|
| Strong evidence for one analysis, and every other candidate contradicted or absent | The verb, confident |
| Strong evidence for an existing rival | The rival, as today |
| An analysis offered on weak evidence, or strong evidence that leaves a rival standing | Today's answer stays the provisional one; the verb is reported as an alternative in an explicit tie |
| Several analyses survive (لم يعد: عَادَ or أَعَادَ) | Tie among them |
| No lookup key and only weak evidence | Today's behaviour, in the first release |
| Function word or exact alias | Existing invariant; no analysis considered |

Two code facts make this explicit work, not a side effect:

- **Ties are same-rank only today.** `tied_with` drops any survivor registered at another rank,
  so a generated rival against a headword would never be reported. Shortened analyses get their
  own category that is allowed into a tie across ranks. The filter stays for everything else;
  removing it would make thousands of ordinary generated forms tie.
- **Support does not outrank the owner today.** `supported` is read only after the owner has
  been removed. The table above replaces that for shortened analyses: strong evidence can
  select, weak evidence can only open a tie.

`tied_lemma_ids` keeps its meaning: the other survivors, without the returned word.

Honest consequence: partly vocalized لا تنسَ becomes a tie between tennis and نَسِيَ, not a
confident verb. A foreign noun may carry a bare final fatha, and لا is weak evidence. The sense
check decides. لَمْ يَقُلْ, fully vocalized, is confident.

### 5.5 Context as a contract

The resolver takes an optional context for one occurrence: the preceding token with its marks,
and whether punctuation or a line break separates them. A break means no context.

| Caller | Change needed |
|---|---|
| `map_tokens_to_lemmas()` | Pass the previous token. Measure how many more tokens reach the verifier as ambiguous, and that target flags still settle. |
| Clitic layer | Receive the context and the analyses: وَيَقُلْ, لَا تَنْسَهُ, لَمْ يُعْطِهِ resolve through a stripped stem. |
| `discover_words_in_text` | Track the previous token before the function-word skip (لم and لا are skipped today); keep punctuation as a boundary; handle a tie before the "already learning" suppression, so a wrong provisional word cannot hide the verb. |
| Snap tap `POST /lookup`, `POST /lookup/sense` | The sentence already arrives as `context`, but only the tapped word is resolved. Take the preceding token from it; with repeated words, use none. A token index from the app would be exact. |
| Snap page pre-match | It stores one result per surface. A context-dependent answer must not be stored that way. |
| Story import | Both resolution passes and the tie cache, which is keyed by surface alone. |
| Textbook scan | No change for context: it reads word lists. Separately, it resolves without the surface's marks today; passing them is its own fix with its own measurement. |

## 6. Measuring before deciding how far to go

A differential replay runs the same frozen snapshot through three policies:

1. Today's resolver.
2. This spec: analyses offered only on positive evidence.
3. Broad: every generated spelling of 3+ letters registered as a key (the first version).

Every occurrence is classified by what changed:

| Before | After | Meaning |
|---|---|---|
| Right word | Another word | Regression |
| Unresolved | Right verb | Recovery |
| Unresolved | Wrong verb | False identification |
| Wrong word | Right verb | Repair |
| Confident | Tie | Added uncertainty |
| Wrong word | Tie holding the right verb | Partial repair |

Changes in confidence and in the candidate list are recorded even when the returned word stays
the same. Corpora: verified sentence words with their preceding token, story words, logged Snap
taps with context, and a sample of book-page tokens chosen because a policy changes them.
Policy 3 is run to learn what it would gain and cost; it is not proposed.

## 7. Acceptance

| Gate | Requirement |
|---|---|
| Generator | Every enabled family has exact vocalized positive and negative examples; CAMeL disagreements read |
| Candidate recall | Every covered test verb appears among the offered candidates |
| Decisive cases | Every unambiguous test row resolves to the right entry, by id |
| Ambiguous cases | Every designated row reports the expected alternatives |
| Look-alikes | No newly wrong identification |
| Unknown words | Newly confident false identifications counted; none accepted without review |
| Verified sentences | Every changed occurrence listed; moves away from the stored link read one by one |
| Imported text | Changed occurrences in the book and Snap samples read |
| Callers | Snap tap, page pre-match, pre-read and story import exercised end to end; تنسَ and تقلْ open the right verb in Snap and pre-read, directly or through the sense check |
| Cost | Added sense checks, verifier ambiguity and latency reported |
| Rollback | With `ALIF_SHORT_VERB_FORMS=0` the replay reproduces today's answers exactly |

The test set is a new executable fixture with the few dictionary entries each case needs, scored
by entry id, with confidence scored separately. The November fixture stays unchanged: its tests
assert recorded counts.

## 8. Stored links: a separate proposal

`lemma_remap.py` cannot be extended to verbs "under the same rules":

- It caches the resolver's answer by surface alone; the point of this work is that one surface
  can be two words.
- `spells_lemma()` knows headwords and noun forms only: تَنْسَ does not spell نَسِيَ. Its guard
  that skips a move when the current word also spells the surface would block the homograph
  repairs wanted here.
- Judge verdicts are keyed by old word, new word and surface, from three sample sentences. One
  verdict cannot cover أَرْضَ in both of its readings.
- Allowing all verbs would re-judge every verb in three tables, not only shortened forms.

Requirements for that proposal: judging per occurrence for ambiguous surfaces, scope limited to
moves reached through a shortened analysis, row-level changes that can be reversed, and a check
that sentence targets stay valid. The environment flag rolls back lookups; it cannot roll back
rewritten links.

## 9. Keeping it right afterwards

- **Corrections report.** Replay the mapping check's corrections, Snap sense-check reroutes and
  "Wrong word?" swaps against the current resolver and group what still fails by pattern.
  Check the log retention first: only 8 days were present.
- **Frequency on ties.** Rare entries hold spellings of frequent verbs (مَشَّ against مَشَى). A
  frequency rule was measured on 18 November and not shipped, because rivals then shared a
  rank. Here they do not. Measure it as a provisional-answer rule for ties, after this work.

## 10. Order of work

1. Correct the baseline: scores by entry id, default and strict separately, confidence, and what
   each caller shows.
2. Build the generator offline and audit it: paradigms, skipped verbs, CAMeL disagreements,
   spellings shared by several verbs.
3. Build the differential replay with the three policies, including imported text.
4. Implement offering, mark comparison, choosing and context behind the flag.
5. Exercise the callers.
6. Ask before deploying.
7. Write the stored-links proposal.

## 11. What changed from the first version

| First version | Why it fails | Now |
|---|---|---|
| A held spelling's verb joins the rival list; an undecided case is a tie | Ties are same-rank only; the verb would never be reported | Own category with cross-rank ties (5.4) |
| لا "supports" the verb | Support is ignored while the owner survives | Weak evidence opens a tie; strong evidence selects (5.2, 5.4) |
| Vowel comparison unchanged | The last letter's vowel is skipped; تنسَ and تقلْ carry their evidence there | Ending rules per family (5.3) |
| Spellings with no key go to the verb | Takes over answers from later layers; no chooser runs on a sole owner | Side index; offered on evidence only; broad policy measured, not shipped (5, 6) |
| One rule builds middle-weak commands | Wrong outside Form I; produced look-alike words | Commands not generated (5.1) |
| Final-weak helper replaced by the new generator | It also builds past and plural forms | Left in place; middle-weak forms added to the target check (5.1) |
| لم, لمّا, لا treated alike; removing non-verbs after لم | لِمَا; لمّا "when"; the rivals are often both verbs | Graded evidence about the form, not the part of speech (5.2) |
| Callers "pass the previous token" | Function-word skip, surface-keyed caches, single-word lookups, word-list scans | Per-caller changes (5.5) |
| Stale-link repair extended to verbs | Surface-keyed cache, noun-only spelling test, verdict key | Separate proposal (8) |
| CAMeL check after release | It is most useful before a form is used | Step 2 |
| "Improves from today's score" | One recovered case would pass | Gate table (7) |

## 12. What was built, and where it departs from sections 5 to 7 (18 December 2026)

The resolver step, the generator, the caller changes for Snap, pre-read, the Snap tap and
story import, and the tests are on branch `sh/word-identification`. The measured result is
in `research/experiment-log.md`, entry "2026-12-18 (2)"; the rules as built are in
`docs/nlp-pipeline.md` § "Shortened forms of weak verbs". Departures from the design:

- **Marks plus a particle select the verb.** Section 5.4 kept the earlier answer whenever
  the marks did not contradict it. As built, when the marks speak for the shortened form,
  a particle precedes, and the marks say nothing for the earlier answer, the verb is
  chosen (لَا تنسَ, لَا تبكِ). The replay showed no wrong move from this rule.
- **No tie without a particle when the earlier answer holds.** أَرْضَ agrees mark for mark
  with "I am content", but outside لَمْ / لَا the holder of a spelling was right 2,366
  times against 68, so no tie is opened there.
- **Registered verbs come first on unvocalized text.** After لم, when the displaced answer
  was not a verb and the vocabulary already registers a verb for the spelling, that verb
  is the provisional answer and the shortened form the alternative (لم أجد).
- **Guards added from the first replay**: plain-alif "I" only after لَمْ, attached pronouns
  only with a particle and compatible marks, no reflexive object, the question particle
  before a particle, two-letter forms only after لَمْ.
- **Not built from section 5.5**: the textbook scan passing the surface's marks, and
  Snap's page pre-match keyed on the preceding particle. Both are listed in `IDEAS.md`.
- **Not run from section 6**: the comparison against registering the forms as ordinary
  keys (policy 3), and samples of book pages and Snap photographs outside the stored
  sentences and stories. The stored material was replayed in both modes.

