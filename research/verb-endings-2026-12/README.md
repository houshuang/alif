# Verb endings page (26 December 2026)

A lesson and quizzes on two points the learner asked for: which verb endings mark the doer and which
the receiver (ـنا, ـها, ـهم …), and how plural ـوا is said. `index.html` is one self-contained file
with font and audio. Answers stay in the browser; "Copy results" exports them. Nothing reaches Alif.

## What the grammar checks show

177 answers on production, 18–26 December 2026. The role category has 10 wrong answers on 9 items:

- Doer and receiver swapped, 6: زارنا جدي, زرنا المدير, رآنا في السوق, سألته أمه, يحبه أولاده, تركهم أبوهم.
  Three of the six turn on ـنا, the only ending that is both "we" and "us".
- The attached pronoun or the doer misread, 4: رآني ("us", twice), رأيته ("who saw him"), سألتُها ("he asked").

The person category has 7 wrong answers on 5 items: تعرفين twice, سأزوركم twice, سمعتم, نسكن, يذهبون.
The page sets these beside the Arabic for what was chosen (not نسكن and يذهبون). The second topic,
sounding the و of ـوا, is the learner's own report; there is no data on it.

## Files

- `content.py`: lesson text, sentence pairs and the quiz items. `{d|…}` marks the doer, `{r|…}` the receiver.
  `HIM_HIS_PAIRS` and `HIM_HIS` cover ـه on the verb (him), on the noun (his) and on both (سألته أمه), added the same day
  at the learner's request: three of the six swapped sentences have this shape.
- `explain.py`: for every quiz question, the steps to the answer and the Arabic for the other answers. Explain (E) shows it
  at any time; before an answer the question counts as missed and comes back.
- `forms.py`: the verb table (زار and سمع, past and present, every doer × receiver).
- `voice.py`: plain text, transliteration and the text sent to the voice.
- `clips.py`: makes the clips (free Edge voice, −30%); `clips.py check [pattern|sentences]` has gemini-4-neon
  transcribe them blind.
- `build.py` + `template.html` → `index.html`.

## What the voice needed

- The silent alif of ـَوْا was read as ā (رَأَوْا as raʾawā, the mistake the page corrects). It is left out of the voice text.
- رَآنَا and رَآهَا lost a syllable; they are sent as رَءَانَا, رَءَاهَا.
- Lone forms ending in ـهُ or ـكَ after anything but a, and زَارَ, keep the final vowel; with a sukun the end was lost.
- سَأَلْنَا alone came out as saʾannā, so the table uses سمع.

After this all 47 of the first sentence clips were heard as written. Among lone forms a final h is faint (سَأَلَهُ, سَمِعَهُ), and I /
you (man) / you (woman) sound the same at a pause (سمعت), as in speech; no listening question depends on either.
