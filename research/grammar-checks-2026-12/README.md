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
- `build_preview.py` → `preview.html`: the same page with both item sets inlined, for opening as a file.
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

## Storing the items

```bash
cd backend
python3 scripts/import_grammar_checks.py ../research/grammar-checks-2026-12/items-v1.json \
  --keep n4,n7,c4,c5,c6,p4,p5,p6,r1,r2,r3,r4,r5,r6,t8,t10
python3 scripts/import_grammar_checks.py ../research/grammar-checks-2026-12/items-v2.json \
  --keep p13,p23,r12,r13,r15,r17,r20,n14
```

Re-running updates items by their Arabic text. Add `--dry-run` to see only the word check.

## The page

Each category's guide (`GUIDES` in `grammar_checks.py`) is shown before its first item in a
visit. Items come one category at a time (`grouped=true`): new and last-wrong items first, items
last answered right at the end. A right answer moves on by itself; a wrong one stays up with the note until
Enter. Undo (Z or Backspace) goes back to the question just answered and removes that answer. "Copy results" exports every answer.
