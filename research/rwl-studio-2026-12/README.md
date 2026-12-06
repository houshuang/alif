# Alif RWL Studio — Synced Reading-While-Listening (2026-12-06)

Live: https://arabic-sound-joins.pages.dev/rwl/

Standalone laptop/tablet Reading-While-Listening (RWL) prototype using free Microsoft Edge TTS (`ar-SA-ZariyahNeural` and `ar-SA-HamedNeural`) with exact `WordBoundary` millisecond timestamps ($0.00 cost).

## Features
- Exact word-by-word synchronized highlighting over real book prose (book's own light shaddas/tanwīn or fully stripped bare text).
- Speed pull controls (`0.70×`, `0.85×`, `1.00×`, `1.15×`) with live effective-WPM readout (~75–125 wpm).
- Two free voices (`Zariyah` female, `Hamed` male) with mid-playback voice switching.
- Click any word to seek playback to that exact word and reveal that sentence's English translation + key word glosses (when Translation is ON).
- Sentence-loop toggle for 60-second shadowing on tricky multi-clause sentences.
- Built-in silent WPM timer to measure silent reading speed before vs. after RWL.

## Pre-loaded Pages (2026-12-06)
1. **`غفوةٌ ذاتَ ظهيرة` (p. 87)** — Abdulaziz Al-Saqabi (~90% coverage, 14.8 w/sent).
2. **`الدُّمية` (*Kukla*, p. 123)** — Ahmet Ümit (~88% coverage, 15.5 w/sent).

## Adding Tomorrow's Snapped Pages (`Capuccino` / `حين إختفى النحل`)
Append a new entry to `PAGES` in `build_rwl.py` (with `(arabic_sentence, english_translation, gloss_dict)` tuples), then rebuild and redeploy alongside `listening-phonology-2026-12`:

```bash
backend/.venv/bin/python research/rwl-studio-2026-12/build_rwl.py
```
