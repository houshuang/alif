# Resolver patterns the mapping check still corrects (18 December 2026)

The mapping check corrects the resolver's answers when a sentence is generated. The first
run of `backend/scripts/resolver_correction_report.py` (10 days of logs, 83 applied
corrections, 52 still wrong after the shortened-verb fix) named the patterns below. Each was
measured on the production snapshot of 18 December with
`research/resolver-patterns-2026-12/replay_switch.py`: every verified sentence word
(256,141) and story word (20,584) resolved with a rule off and on, compared with the stored
link. Two rules were built behind switches and switched on on 20 December 2026
(rollback: set the switch to `0`).

## 1. Indefinite accusative: كِتَابًا read as كَ + تَابَ

In the default mode (sentence generation, `map_tokens_to_lemmas`) the accusative alif is
not removed before the clitic parse, so كِتَابًا becomes "like" + تَابَ "repent" + ا, لَبَنًا
becomes لُبّ + "our", لِبَاسًا becomes لِ + بَاس. Snap and pre-read (strict mode) already
resolve the word without its alif first. `ALIF_ACCUSATIVE_ALIF_FIRST=1` applies that one
rule in the default mode; the rest of the strict mode (the narrower CAMeL fallback, which
loses verified pairs) stays out.

| | Sentence words | Story words |
|---|---|---|
| Changed | 583 | 47 |
| Onto the stored link | 423 | 20 |
| Away from the stored link | 79 | 13 |
| Neither before nor after | 14 | 9 |
| Same word, tie added | 67 | 5 |

The 92 moves away from the stored link, read one by one:

- **Plural entries (at least 31 of the 79 sentence words):** أَيَّامًا goes to أَيّام instead of يَوْم, أَفْلَامًا to أَفْلام, دُرُوسًا to
  دُرُوس. These plurals are separate dictionary rows with their own review state (أَيّام has 120
  sentence links, أَطْفَال 266), and their other case forms already go there. The rule only makes
  the accusative consistent. Whether such plurals should be variants of the singular is a
  separate question (section 4).
- **Stored errors repaired (most of the rest):** كِتَابًا stored on تَابَ, بَدَلًا on دَلَّ, فَضْلًا on ضَلَّ,
  خمسين بحارًا on بَحْر (it is بَحَّار "sailor"), مُصِرًّا on مِصْر.
- **Newly wrong (3):** مُلْقِيًا to لَقِيَ (was أَلْقَى, right), مَنِيًّا to مِن, وَكَيْكًا to كَيْ (was
  unresolved).

Two existing tests state the old default behaviour (the match was a CAMeL guess) and need
their expectation changed when the switch goes on.

## 2. A whole-word match the marks contradict: فَأَخَذَ read as فَخِذ "thigh"

A token that spells a dictionary key as a whole is never parsed into clitic + word, even
when its marks contradict that entry: فَأَخَذَ → فَخِذ, بِعِيدِ → بَعِيد "far", بِدُونِ → بَدَا,
وَهُمْ → وَهَمَ "imagine", فَرَدَّ → فَرَدَ. `ALIF_CONTRADICTED_EXACT_YIELDS=1` lets the
whole-word match give way when (a) the marks contradict every stored spelling of it, (b)
the clitic parse is not a tie, (c) the marks positively fit the clitic stem's entry, (d)
what follows the stem can be a pronoun (يَدْهَنُ is not يَد + هُنَّ), and (e) a particle ending
in sukun keeps it (فَقَدَ is not فَ + قَدْ, the case the exact-alias invariant guards).

| | Sentence words | Story words |
|---|---|---|
| Changed | 228 | 26 |
| Onto the stored link | 194 | 5 |
| Away from the stored link | 21 | 17 |
| Neither before nor after | 13 | 4 |

The 38 moves away were read: they are stored errors (فَأَخَذَ stored on فَخِذ nine times,
بِسِرِّ on بَسَرَ, وَشَمَّ on وَشْم "tattoo", بِطِينِ on بَطَّة "duck") or a plural row (لِبَنَاتٍ to بَنات);
none was found newly wrong. Among the "neither" rows وَجَدَّتِي moves from وَجَدَ to جَدّ, still
not جَدَّة. The full test suite passes with the switch on.

## 3. What the two rules do not reach

The most frequent misreads of this kind are untouched, because the clitic layer itself
returns the whole-word match first, or the marks fit both readings:

| Token | Read as | Is | Verified words |
|---|---|---|---|
| وَفِي, وفي | وَفِيّ "loyal" | وَ + فِي | 92 |
| عَمِّي | أَعْمَى (plural عُمْي) | عَمّ + my | 24 |
| جَدَّتِي | جَدّ "grandfather" | جَدَّة + my | 21 |
| نَبَاتِيّ | نَبَّأَ (a generated verb form) | نَبَاتِيّ | 16 |
| ابْنِي | بَنَى (command) | اِبْن + my | 5 |
| نَفْسِي, زَمَنِي, خَالِي | the adjective in ـِيّ | noun + my | 14 |

These need one step that lists every reading of a token (whole word, each clitic parse,
generated form) and scores them by the marks, with a rule for the final shadda of ـِيّ and a
prior for particles (وفي without marks is "and in"). That is a design of its own, in the
shape of the shortened-verb work: spec, side-by-side replay, then a switch.

**Update 20 December 2026.** Tracing these showed three causes rather than one: the suffix
list has no ـي (now `_my_reading()`), the clitic layer returns the whole word for وَفِي (now
covered by the contradicted-match rule), and نَبَاتِيّ / جَدَّتِي came from mislabelled dictionary
rows (`scripts/fix_resolver_data_2026_12_20.py`). Figures: experiment log "2026-12-20 (2)".

## 4. Other findings

- **Plural rows beside their singulars** (أَيّام / يَوْم, أَفْلام / فِيلْم, دُرُوس / دَرْس, رِجال / رَجُل,
  أَطْفَال / طِفْل): each has its own review state and 30 to 270 sentence links. The learner is
  scheduled twice for one word. Merging needs the variant machinery and a look at each pair.
- **رَأَى resolves to رَأْي as a CAMeL guess** although lemma 4576 رَأَى exists; unexamined.
- **Stored links that are wrong among verified sentences** show up in every replay
  (أنني on آنٌ, مَعِي on لَمَعَ, مِنِّي on مَنِيّ "semen", بَقِيَ on أَلْقَى). The resolver already
  disagrees with them; `lemma_remap` moves only nouns, adjectives and shortened verbs.
