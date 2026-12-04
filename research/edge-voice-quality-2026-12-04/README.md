# Free Edge voice: does it say what the tashkeel says? (2026-12-04)

Before using the free Microsoft Edge voice `ar-SA-HamedNeural` for Hear first in reading review
(experiment log 2026-12-04 (2)), we checked whether it pronounces the vowels written in Alif's
sentences. Nobody on the project can judge Arabic audio by ear, so the check is a round trip: the
voice reads fully vowelled text, then an audio model transcribes what it hears with full tashkeel,
and the two are compared word by word.

## Method

- **Material:** 20 random active generated sentences (170 words), 8 minimal pairs (كَتَبَ/كُتِبَ,
  عَلِمَ/عَلَّمَ, first-person أَكْتُبُ against أُكَلِّمُ and أُرْسِلُ, ض/ظ), and 5 controls: copies of
  sentences with two case endings deliberately made wrong.
- **Judges:** `gemini-4-neon` (asked to write the vowels as spoken, not as grammar expects) and
  `gemini-3.5-transcribe` (a speech-to-text model).
- **Why the controls:** a language model tends to write the grammatical vowel it expects. If it
  reports the deliberately wrong vowels, it is listening, and the voice is following the text.
- Scripts: `round_trip.py` (run on the server, which has the keys and `edge-tts`), `analyze.py`.
  Raw output: `results.json`.

## Results

| Measure (20 app sentences) | gemini-4-neon |
|---|---|
| Words recognised | 169 / 170 |
| Vowels inside the word as written | 165 / 169 (98%) |
| Case endings as written (all words except the sentence's last) | 134 / 149 (90%) |

- **Minimal pairs:** all 8 heard as written: passive كُتِبَ, the shadda in عَلَّمَ, أُ on forms II
  and IV against أَ on form I, and ض/ظ.
- **Controls:** the judge reported most of the deliberately wrong endings (for example الطَّالِبَةَ,
  الأَسَاتِذَةَ, اليَوْمُ, بَعْدُ, and هِيُ). So the voice reads the tashkeel it is given, even when it is
  wrong, and the judge mostly reports what it hears. It "corrected" two of the ten (نَحْوُ heard as
  نَحْوَ, الطَّالِبَ heard as الطَّالِبُ), so it still has some grammatical bias.
- **Most case-ending differences are pauses:** the voice pauses at commas and drops the final vowel
  there (الْمَلَلْ، / الدُّولَابْ، / مَحْظُوظَةْ،), as a careful human reader would. A few look like real
  slips or judge errors: سَالَمَ heard as سَالَمُ, الْعُضْوُ heard as الْعُضْوَ, and tanwin dropped on بَكْرٌ.
- **`gemini-3.5-transcribe` writes no vowels**, so it cannot judge vowels. As a check on whether the
  words can be understood, it misheard about 1 word in 10, mostly rare words (تِرُّ, الكَنَّاس) and
  one ط/ت case (فِطْنَة written as فتنة).

## Verdict

Good enough for Hear first. Inside words the voice follows the tashkeel almost perfectly, which
matters most for the sound patterns the learner noticed (أُ/أَ, shadda, passive vowels). Case endings
are mostly pronounced, but not at commas. Treat a heard ending at a pause as normal pausal reading,
not as a mismatch with the text.

Limits: one judge, 20 sentences, and the judge itself sometimes corrects toward grammar. The audio
clips are not in Git; a copy was given to the learner to listen to.
