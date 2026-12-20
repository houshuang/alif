# Grammar checks (December 2026)

One Arabic word or sentence, four English translations that differ in a grammar point. The
learner grades sentence cards on the core idea of each word, so misread person, number, tense
or who-did-what leaves no trace in review data; these items ask for it directly.

Built inside Alif: tables `grammar_check_items` / `grammar_check_answers`, service
`backend/app/services/grammar_checks.py`, API `/api/grammar-checks`, test page at
`/api/grammar-checks/page`. Nothing here touches lemmas, FSRS or acquisition (experiment log
2026-12-18).

## Files

- `items-v1.json`: the first 50 items. The first option is the correct one; the page shuffles them.
  `display` is set when the bare text does not decide the answer (one item, the passive كُتب).
- `items-v2.json`: 40 more items aimed at what the first run missed (person 13, role 9, tense 9,
  number 7, comparative 2). Words checked the same way; eight kept although flagged (known words
  under 60 days or resolver misreadings).
- `items-v3.json`: 30 drill items on the two stable weaknesses from the second readout (role 18:
  a verb with an object pronoun, with and without a named doer, in both directions; number 12:
  broken plurals against singulars with ـًا). Each has a breakdown of the form in `note` (one
  line per point) and `contrasts`: the Arabic that each wrong option would be, shown under the
  option after a wrong answer. Since 2026-12-20 the number and role items of the first two
  sets carry `contrasts` as well (36 items). No unknown words; 17 kept although flagged, for the same known
  words under 60 days and resolver misreadings as before (plus كتابا, زرنا, مدنا, أباها, أمنا, ابني).
- `build_preview.py` → `preview.html`: the same page with the three item sets inlined (ids 1–50, 51–90, 91–120), for opening as a file.
  Answers stay in the browser's localStorage and do not reach Alif; "Copy results" exports them.

## The first set

| Category | Items | What differs between the options |
|---|---|---|
| number | 10 | singular, dual, broken and sound plurals |
| comparative | 8 | "more than", "the most", and which side is compared |
| person | 11 | verb endings and attached pronouns |
| role | 10 | who did it and to whom; object pronouns; one passive |
| tense | 11 | past, present, سـ/سوف, لم, لن, لا, كان + present, قد |

Every item was checked on production against words with stability of 60 days or more. Four
items were rewritten because a word was not known (عطلة, مصنع, قطار, خبر). Sixteen were kept
although flagged: رأى, قديم, درس, أحبّ and زار are known words below 60 days of stability, and
the rest are resolver misreadings of inflected forms (أمّه, كتابًا, سأزوركم, مدن, سيكون).

## First run (18 December 2026)

All 50 items, text without tashkeel, in the standalone preview (`results-2026-12-18.json`).
The learner reports that some misses were wrong keys; the page had no way to take an answer
back at the time, so the figures below include them.

| Category | First answer right | Median time |
|---|---|---|
| number | 6 of 10 | 9.0 s |
| comparative | 7 of 8 | 10.0 s |
| person | 7 of 11 | 11.1 s |
| role | 9 of 10 | 14.5 s |
| tense | 9 of 11 | 7.4 s |
| all | 38 of 50 | 9.8 s |

Misses: dual read as plural (رجلان), feminine plural read as singular (الطالبات يدرسن, نساء),
أخ read as plural after أخوات; تعرفين as "they", سأزوركم as "we", سمعتم as "they", نسكن as "he";
لم as "will not", كان يعمل as present; أجمل مدينة رأيتها as "more beautiful than"; رآني as "saw us"
(the same wrong answer in both passes).

## Second readout (18 December 2026)

`results-2026-12-18-second.json`: every answer in the browser up to 12:52 local time, 161 answers
over all 90 items (the first run, the 40 new items, and re-answers). From the second set on, the
page had undo, so those misses are not wrong keys.

First answer to each item:

| Category | First set | Median | Second set | Median |
|---|---|---|---|---|
| number | 6 of 10 | 9.0 s | 6 of 7 | 10.8 s |
| comparative | 7 of 8 | 10.0 s | 2 of 2 | 7.7 s |
| person | 7 of 11 | 11.1 s | 12 of 13 | 8.7 s |
| role | 9 of 10 | 14.5 s | 6 of 9 | 10.4 s |
| tense | 9 of 11 | 7.4 s | 9 of 9 | 6.5 s |
| all | 38 of 50 | 9.8 s | 35 of 40 | 8.4 s |

The second set followed the category guides. Re-answers of first-set items: 46 of 54 right; six
items answered right the first time were missed later (4, 18, 31, 33, 35, 44).

What the misses show, strongest first:

- **Object pronoun on the verb, doer after it.** Seven misses on six items, each time with doer
  and receiver swapped or the pronoun misread: رآني المعلم ("saw us", twice), سألته أمه ("he
  asked his mother"), زارنا جدي ("we visited my grandfather"), رآنا ("we saw him", 18 s), تركهم
  أبوهم ("they left their father", 60 s). Two of these were answered right on first sight and
  wrong on the second, so the right answers are not stable either. الرجل الذي رأيته was read as
  "the man who saw him" on the second pass.
- **Broken plural with accusative ـًا read as singular.** رجالا "a man" twice; بيوتا "an old
  house" twice after one right answer. Four misses in five answers. The other number items were
  right on re-answer (dual, نساء, الطالبات, أخ).
- **Person.** Much better after the guide (12 of 13). Still unsteady: تعرفين (wrong, right, wrong,
  right over four answers: "they", "she"), سأزوركم (wrong twice with different errors, then right),
  يذهبون read as "you (several)" once.
- **Superlative أفعل + noun.** Right more often than not but slow: أجمل مدينة رأيتها took 51 s and
  39 s; أكبر إخوته was right in 11 s, wrong at 17 s ("older than his brother"), right at 97 s.
- **Tense and negation.** 9 of 9 on the second set; لم and كان + present were right on every
  re-answer. One later miss, لا يأكل as "Do not eat!", is a different point (لا + he-form is a
  statement).

Item 71 (البنت التي سألتها عن الطريق, missed twice as "the girl who asked her") was a faulty item:
without marks سألتها is also "she asked her". It now shows one mark (سألتُها, `display`). Those two
misses are not counted in the first pattern above.

## Storing the items

```bash
cd backend
python3 scripts/import_grammar_checks.py ../research/grammar-checks-2026-12/items-v1.json \
  --keep n4,n7,c4,c5,c6,p4,p5,p6,r1,r2,r3,r4,r5,r6,t8,t10
python3 scripts/import_grammar_checks.py ../research/grammar-checks-2026-12/items-v2.json \
  --keep p13,p23,r12,r13,r15,r17,r20,n14
python3 scripts/import_grammar_checks.py ../research/grammar-checks-2026-12/items-v3.json \
  --keep n18,n20,n21,n24,r21,r22,r24,r25,r26,r27,r28,r29,r30,r31,r32,r34,r42
```

Re-running updates items by their Arabic text. Add `--dry-run` to see only the word check.

## The page

Each category's guide (`GUIDES` in `grammar_checks.py`) is shown before its first item in a
visit. Items come one category at a time (`grouped=true`): new and last-wrong items first, items
last answered right at the end. A right answer moves on by itself; a wrong one stays up with the note until
Enter. Undo (Z or Backspace) goes back to the question just answered and removes that answer. "Copy results" exports every answer. After a wrong answer the note lines are listed and, for items that
have `contrasts`, each wrong option shows the Arabic that would say it.
