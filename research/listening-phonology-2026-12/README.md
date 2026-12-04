# How Arabic words join when spoken (2026-12-04)

Live: https://arabic-sound-joins.pages.dev

A reference page for the Listening Ladder: where words start, hamzat al-waṣl and helping vowels,
sun letters, tāʾ marbūṭa and pausal forms, the case and mood endings worth predicting, and what
survives in spontaneous MSA. Every example has audio in the Easy Listening voice (Zariyah) slow
(−30%) and at normal speed. `content.py` holds the rules and examples, `build.py` makes the clips
(cached in `audio/` by text and rate) and `index.html`.

Checked with gemini-4-neon as a blind listener: helping vowels (mina l-, ʿani l-, qālati l-,
ʿalaykumu s-), sun-letter doubling, waṣl elision and vowel shortening are produced as written.
The voice puts the last word of a sentence in pausal form, so transliterations show that, and it
keeps -an at a pause where careful speakers say -ā; the page says so. Nūn/tanwīn assimilation
(mir-rabbihi) is described without audio because the voice does not produce it.

Rebuild and redeploy:

    backend/.venv/bin/python research/listening-phonology-2026-12/build.py
    # copy index.html and audio/ to a scratch folder, then:
    npx wrangler pages deploy <folder> --project-name=arabic-sound-joins --branch main
