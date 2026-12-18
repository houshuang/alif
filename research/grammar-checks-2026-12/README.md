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
- `build_preview.py` → `preview.html`: the same page with the items inlined, for opening as a file.
  Answers stay in the browser's localStorage and do not reach Alif.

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

## Storing the items

```bash
cd backend
python3 scripts/import_grammar_checks.py ../research/grammar-checks-2026-12/items-v1.json \
  --keep n4,n7,c4,c5,c6,p4,p5,p6,r1,r2,r3,r4,r5,r6,t8,t10
```

Re-running updates items by their Arabic text. Add `--dry-run` to see only the word check.
