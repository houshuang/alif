# Arabic numbers by ear (2026-12-11)

Live: https://arabic-sound-joins.pages.dev/numbers/

Listening practice for numbers and years, asked for because they are frequent in podcasts. A clip plays, the
learner types the digits, and the answer is checked as the last digit is typed. Typing rather than choosing
forces the units-before-tens reversal (ستة وخمسين → 56). A wrong number that exists in the same set can be
played against the right one; a miss returns after 4 and 13 cards and stays in "Missed" until it has been right twice.
Hands-free mode plays, waits, shows and repeats without typing. Progress stays in the browser; nothing touches
Alif's database.

The page opens on **Learn** (asked for the same day: "teach me first, assume I don't know, let me go fast if I
remember"): 15 steps from 1–10 to sentences. A step shows two or three numbers (slow Zariyah clip, transliteration, each
piece with its value), asks them, and closes with a mixed round plus two numbers from earlier steps. "Know it" skips
the first question for a number; "Test me" passes a step on six right answers, and one miss switches to teaching
without repeating what was right. Pattern steps teach four or five examples and ask numbers not shown. Only everyday
forms are used until "Other forms". **Practise** is the free drill over all sets.

- `learn.py`: the steps, their one-line rules and what each teaches and asks. `translit.py`: transliteration of this
  page's own phrases.
- `numbers_ar.py`: number words as everyday speech (no endings, -īn), everyday with *miyya*, and with full
  endings (nominative alone, genitive after عام with masculine units or سنة with feminine units).
- `content.py`: the sets and the sentence templates. Sentences are generic so a year cannot be guessed from
  history or remembered from the sentence.
- `audio.py`, `build.py`: clips from 19 free Edge voices in 12 countries, and `index.html` from `template.html`.
  Clips (`audio/`) are not in Git; they are rebuilt free of charge. Speed is changed in the browser.
- `checked.json`: what gemini-4-neon heard in each clip, as digits, without seeing the text. The build leaves
  out any clip heard as another number.

A ten said alone and closed with a sukun was cut short by several voices (sabʿīn heard as sabʿ), and Zariyah says
أَلْفْ and أَلْف. as "al"; those are sent without the sukun.

Rebuild and redeploy:

    GEMINI_API_KEY=... backend/.venv/bin/python research/number-listening-2026-12/build.py --check
    research/number-listening-2026-12/deploy.sh

The page shares the `arabic-sound-joins` Pages project (the account has no room for new projects). A deploy replaces
the whole site, so `deploy.sh` publishes the sound-joins page and this one together.
