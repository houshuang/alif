# How Arabic words join when spoken (2026-12-04)

Live: https://arabic-sound-joins.pages.dev

A reference page for the Listening Ladder: where words start, hamzat al-waṣl and helping vowels,
sun letters, tāʾ marbūṭa and pausal forms, the case and mood endings worth predicting, and what
survives in spontaneous MSA. Every example has audio in the Easy Listening voice (Zariyah) slow
(−30%) and at normal speed. `content.py` holds the rules and examples, `build.py` makes the clips
(cached in `audio/` by text and rate) and `index.html`.

Reviewed 2026-12-04 by Claude Fable (text only) and gemini-4-neon (text plus every clip). Changes
from that: the pause rule moved to the start and now covers -un/-in, ة and -hu; -an described as
kept on adverbs and set phrases but usually dropped on ordinary objects; examples that hid their
ending at a pause got a following word; the tanwīn + al- helping vowel, form-I imperatives, n→m
before b, one-letter prefixes, -hi/-him after ī/ay, sound masculine plurals and duals added;
the Quranic-only nūn assimilation removed; transliteration notation unified.

The voice needed respelled input to say what the page describes (`build.voice_text`, measured by
transcribing each clip with gemini-4-neon): a final short vowel is removed so the last word is in
pause, pausal ة is sent as هْ (ةْ is read -at), a final shadda gets a sukun (otherwise -a), and
tanwīn goes after the alif (جِدًّا was read jidannā). Three examples where the voice put a glottal
stop on a waṣl alif carry their own voice text without the alif; doing that for every junction
broke ones the voice already got right. After these, gemini-4-neon heard all 57 slow clips as
transliterated. Nūn/tanwīn assimilation is not produced by the voice and is not taught here.

Rebuild and redeploy:

    backend/.venv/bin/python research/listening-phonology-2026-12/build.py
    # copy index.html and audio/ to a scratch folder, then:
    npx wrangler pages deploy <folder> --project-name=arabic-sound-joins --branch main
