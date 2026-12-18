# Handoff: make Alif identify words correctly, starting with shortened weak verbs

## Front page

**Goal.** Alif should know which word a token is. It reads تنسَ ("forget", after لا) as تِنِس "tennis".
Fix that family of errors at its source, then the dictionary entries that are wrong in the same way.
The learner asked on 18 December 2026: "write handoff for an agent to strengthen quality including tenis etc".

**Why it matters to the learner.** Weak verbs shortened after لم / لا are the largest verb pattern they
miss while knowing the verb: تنسَ, أرضَ, تبكِ, تعنِ, يأتِ, يحلْ are open in the form ledger with no correct
reading yet. Alif is meant to write sentences that practise them. It cannot do that reliably while it
misreads them.

**What was measured (production, 18 December, read-only).**

| Measure | Result |
|---|---|
| Stored links after لم / لا in active sentences, short Form I weak verbs | 27 of 28 plausible |
| The same 28 tokens through `lookup_lemma_id` today | 11 right, 17 wrong |
| Active generated sentences holding one of about 37 common shortened forms after لم / لا | 17 of 1,953 active sentences |
| Inactive generated sentences holding one | 53 |

So what is on screen in sentence review is mostly right, because the mapping check repairs it. Wrong
results can reach callers with no such check (Snap, lookup, pre-read, textbook scan, story import), and
these forms are rare in the active stock. Why the 53 are inactive was **not** established.

Reproduce the first two rows with `research/weak-verb-resolution-2026-12/measure.py` (copy to `/tmp` on the server and
run as in `.claude/skills/server-ops.md`). It accepts any verb whose root fits the spelling, so it can
count a wrong verb as right, and covers only three-letter verbs after لم / لا.

**Likely cause, read from the code.** `_final_weak_verb_forms()` in `sentence_validator.py` already
builds لم يَرْمِ-type forms, but only `verb_target_inflections()` uses it, to check a sentence's target.
`docs/nlp-pipeline.md` says nothing is registered as a lookup key, so the resolver never sees them.
Middle-weak verbs (يقلْ, ينمْ, يحلْ) have no equivalent at all.

**Next step.** Build a hand-checked test set of real tokens with their neighbouring words, record today's
score, and only then change the resolver.

## Work, in order

1. **Test set.** Real tokens from sentences, stories, Snap contexts and easy pages 1-10, with and without
   tashkeel. Include the opposite cases, where the other word is right: أَرْض "ground", أَقَلّ "fewer",
   أَعَدَّ "prepared", يَقِلُّ, حَلَّ, تِنِس itself. Report both error directions separately.
2. **Resolver.** Offer the shortened form as a candidate for its verb. Two facts limit the design:
   - The lookup holds one lemma per spelling, and a plain new key can take over an existing word. A
     generated key did this before (الفحين captured فحين, see "Verb Conjugation Recognition").
   - Vowel marks settle some pairs (يَقُلْ / يَقِلَّ) but not all: أَرْضَ "be pleased" and أَرْضَ "ground"
     (accusative) are spelled the same, so the preceding لم / لا must count. `map_tokens_to_lemmas()`
     sees the sentence; `lookup_lemma_id()` sees one token. Where nothing decides, return a tie
     (`homograph_tie`), not a guess.
3. **Stored links.** Re-resolve stored words the fix changes. `lemma_remap.py` moves only nouns and
   adjectives today and has a contextual judge; verbs need the same judge. Back up first, dry run first.
4. **Supply.** Find out why sentences with these forms are inactive or never written. Only then let
   generation ask for open patterns (`form_patterns.py`), including forms never shown.
5. **Dictionary entries seen to be wrong or thin.** Through the gloss gate and normal import only:
   - 2125 رَكَّب "to ride": the headword means "to install"; "to ride" is رَكِبَ. State: known.
   - 3615 خَسَّرَ "to cause loss; to lose": "to lose" is خَسِرَ. Suspended.
   - 4144 فَارِس "Farsi, horseman": the learner "didn't know Fars"; Persia (فارس) has no entry.
   - 195 زَارَ "visited" and 3573 رَبِح "profited": glossed in the past, unlike other verbs.
   - صَدَّقَ "to believe" and مَجْنُون in مَجْنُونًا did not resolve; check entry against lookup.
   - Then check the glosses of all known verbs for the رَكَّب type: a Form II headword with a Form I meaning.
6. **Small, independent.** Have the Arabic of easy pages 6-10 (`research/easy-pages-2-2026-12/stories.json`)
   proofread by an independent model call. Its author checked vocabulary only. Report errors with the
   corrected line; the learner may already have printed them.

**Done means:** the test set improves on shortened verbs, no opposite case gets worse, تنسَ and تقلْ open the
right word in Snap and pre-read, and `docs/nlp-pipeline.md` and the experiment log say what changed.

## The learner's words, still in force

- 18 Dec: "i didn't recognize afshad / tansa (forget) ... I didn't know Fars. tin I kind of remembered later on."
- 18 Dec: "we already have a way of marking missing because of form in alif today but i don't think we do
  enough with it today?" Build on the existing ledger; a separate log was proposed and dropped after this.
- 18 Dec, on fixing the ledger, grouping forms by pattern, using patterns in sentences, and paper
  findings: "yes to all". Tagging in the app was to stay as it is.
- 18 Dec: "deploy, and write handoff for an agent to strengthen quality including tenis etc". That deploy
  is done. It does not cover deploying your work; ask.

## Decisions already made

- Form findings never open a whole-word miss, because another form of the word could then close it.
- A vague family ("some present tense") proves nothing: يشاهد does not close أشاهد.
- Patterns wait for the paper test (pages 6-10) before they change sentence selection.
- Generated forms were deliberately kept out of the lookup on 18 November 2026. Read that entry and
  PRs #312, #314, #318, #319, #322 and #327 before reversing it.

## Not confirmed

- That unchecked callers actually showed the learner a wrong word for these forms. The risk is read from the code.
- Why تعطيني was underlined. It is in the ledger; the learner has been told and has not said otherwise.
- `form_patterns.py` was tested on nine forms and read over for the open list, not measured. It files
  المُعْتَقَدَاتِ (a noun linked to a verb) under "past tense or command".

## Limits

- `CLAUDE.md` Hard Invariants on running-text mapping, exact aliases, `apply_corrections()`, the gloss
  gate and lemma creation all apply. Do not loosen their tests.
- Do not disturb the running `verb_phrase_forms_v1` trial.
- Never ask the learner to rule on glosses or Arabic; judge, measure, apply.
- Production data: back up with `.backup`, dry run, log the action. Work in your own worktree.

## Where things are

- Live since 18 December: PR #419 (`form_recovery_service.py`, `form_patterns.py`,
  `scripts/form_recovery_report.py`, `scripts/log_page_findings.py`). Backup before it:
  `/opt/alif-backups/alif_pre_form_recovery_20261218_111608.db`.
- After the recount 33 forms are open. List: `form_recovery_report.py`, on the server.
- Earlier findings on the same problem: `IDEAS.md`, search "Weak verbs lose", "New verb lemmas catch"
  and "Resolver misreads"; `research/analysis-2026-11-18-resolver-collisions.md`.
- Paper readings: `research/easy-pages-2026-12/readings.json`. Printed pages 6-10:
  `~/Dropbox/Arabic/easy-pages-6-10`.
- The learner's messages in full: the `.record.md` of the same name in `research/handoffs/` of the main
  checkout. Untracked on purpose, because this repository is public; do not commit it.
