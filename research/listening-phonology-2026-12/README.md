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
    research/number-listening-2026-12/deploy.sh

A deploy replaces the whole site, and `/numbers/` (`../number-listening-2026-12/`) lives on it too; the script
publishes both. Deploying this folder alone on 2026-12-06 removed `/rwl/`, which was published separately.

## 2026-12-06 Expansion

Added four new reference sections to `content.py` (who did what / attached pronouns; verb vs. noun, passive & `u-` prefix; person, number & `لم/لن/لا` negation; MSA verb+preposition & discourse skeleton chunks) plus `drills_content.py`, turning the site into three tabs:

1. **Guide** — all 11 phonology and morphosyntax sections with slow (−30%) and normal free Edge (`Zariyah`) audio. Original 7 sections preserve their verified `voice_text()` clips; all new material uses `app.services.arabic_voice.for_voice()`.
2. **Ear & Eye Drills** — 44 forced-parsing minimal-pair items across 4 categories, toggleable between **By Ear** (audio first, Arabic hidden) and **Unvocalized Reading** (silent; excludes 9 vowel-dependent ear-only items so every unvocalized question is unambiguous).
3. **Clause & Speed** — progressive clause-by-clause unfolding of 6 multi-clause MSA sentences (22–36 words, with referent/pivot notes and full-sentence audio) plus a 40-item **Fast Eyes** unvocalized chunk flush (`1.5s / 2.0s / 3.0s` pace bar).

## 2026-12-06 Contrasting pairs

New Guide section “Hear the difference: contrasting pairs” (`content.py` id `pairs`, rendered from a rule's
`pairs` list with A/B/C cards and “compare slow / compare normal” buttons that play the group in turn).
Groups: al- as a held sun consonant vs no article (هَذَا كِتَابُ طَالِبٍ / الطَّالِبِ), phrase vs sentence
(الرَّجُلُ الْوَسِيمُ / الرَّجُلُ وَسِيمٌ, هَذَا الْكِتَابُ / هَذَا هُوَ الْكِتَابُ), doubled consonant and long vowel
(حَمَام / حَمَّام, دَرَسَ / دَرَّسَ, قَتَلَ / قَاتَلَ), vowel-only contrasts (person, passive), and pairs that merge
in speech (كَتَبْتُ / كَتَبْتَ at a pause). Clips use `for_voice`. A blind gemini-4-neon transcription of all 30
slow clips heard every intended contrast (held ṭṭ/ṣṣ/mm/rr, article l present or absent); clip lengths
alone do not show it, because the voice keeps nearly equal durations.
