# Slower, clearer review audio: voice comparison (2026-12-04)

The learner found the free voice too fast for Hear first and heard connected-speech forms
("itaqlid", "ilqird", "ilnadil") in sentence 62287. He asked for something much slower and clearer,
whether other free voices exist, and whether a Quran-style reading would be more standard.

## The connected-speech forms are correct fusha

`gemini-4-neon` transcribed the clip as *bi-sababi taqlīdi-l-qirdi lin-nādil, ṭarufa
mašhadu-l-musalsali-l-fukāhī* and found nothing clipped. After a vowel, the *a* of *al-* drops
(hamzat al-waṣl), so the previous word's case vowel runs into the *l*: *taqlīdi l-qird* sounds like
"taqlīdil-qird", *mashhadu l-musalsal* like "mashhadul-musalsal". Before a sun letter the *l*
assimilates: لِلنَّادِلِ = *lin-nādil*. Dialect *il-* is different: it replaces *al-* even at the
start of speech.

## Word by word: rejected

Each word spoken separately with 450 ms gaps (`word_by_word_prototype.py`) gives a full *al-* on
every word, but the voice reads each word in pausal form: case endings disappear (*bisabab taqlīd
al-qird*), and in one sentence فِي came out as "fa".

## Voices compared

Four sentences, 35 words, 31 case endings not at the sentence end; `gemini-4-neon` transcribed each
clip with tashkeel and rated clarity for a beginner (`voice_compare.py`).

| Voice | Cost | Total length | In-word vowels | Case endings | Clarity |
|---|---|---|---|---|---|
| Edge `ar-SA-HamedNeural` −35% | free | 35 s | 34/35 | 25/31 | 4–5 |
| Edge `ar-SA-ZariyahNeural` −30% | free | 33 s | 34/35 | 27/31 | 4 |
| Gemini `gemini-3.8-flash-tts`, tag `[slowly and very clearly, like a patient teacher]` | ≈ $0.002 a sentence | 43 s | 34/35 | 29/31 | 4 |
| Gemini, tag `[slowly and precisely, like a calm Quran recitation without melody]` | ≈ $0.002 a sentence | 44 s | 34/35 | 29/31 | 4 |
| OpenAI `gpt-4o-mini-tts`, voice onyx, teacher instructions | ≈ $0.002 a sentence | 31 s | 33/35 | 30/31 | 4–5 |

- Edge's missed endings are mostly pausal forms at commas, plus a few real slips (سَالَمَ heard as
  سَالَمُ, الْعُضْوُ as الْعُضْوَ). The paid voices follow the written endings more consistently.
- **Gemini TTS speaks any instruction placed in the text**, including a short "Say slowly: …" prefix,
  and rejects a system instruction (400). A bracketed tag before the text works and is not spoken.
  `results_round1.json` holds the invalid first round, where the instructions were read aloud.
- The murattal tag did not change anything measurable from the teacher tag.
- The judge is one model with some bias toward grammatical endings; four sentences is a small sample.
  The learner is choosing by ear from the clips (kept out of Git).

## Quran-style voices

No Quran-recitation TTS model is publicly available. Tajwīd recitation would also add sounds that
ordinary fusha does not have (elongation, nasalisation, assimilation across words). The closest open
option is models trained on ClArTTS, a 12-hour diacritized Classical Arabic audiobook read by one
careful male speaker: MBZUAI's ArTST (`speecht5_tts_clartts_ar`) and a community Spark-TTS Arabic
fine-tune. An F5-TTS fine-tune for diacritized MSA also exists. They need local installation and
ideally a GPU; not tested yet.

## Change made

The free voice ran at −35% (Hamed) for an hour, then the learner chose B by ear: `FREE_VOICE` is
now `ar-SA-ZariyahNeural` at `FREE_RATE = "-30%"` (`app/services/tts.py`), for all free audio
(Hear first, Listening Mode, confusion-pair words).
