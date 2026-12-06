import hashlib
import logging
import json
import os
from pathlib import Path
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

ELEVENLABS_BASE_URL = "https://api.elevenlabs.io/v1"
DEFAULT_MODEL = "eleven_multilingual_v2"
DEFAULT_VOICE_ID = "G1HOkzin3NMwRHSq60UI"  # Chaouki — MSA male, clear neutral accent
DEFAULT_VOICE_SETTINGS = {
    "stability": 0.85,
    "similarity_boost": 0.75,
    "style": 0.0,
    "speed": 0.7,
    "use_speaker_boost": True,
}

# Voice pool for story audio rotation — one voice per story
ARABIC_VOICE_POOL = [
    {"id": "G1HOkzin3NMwRHSq60UI", "name": "Chaouki"},
    {"id": "onwK4e9ZLuTAKqWW03F9", "name": "Daniel"},
    {"id": "TX3LPaxmHKxFdv7VOQHJ", "name": "Liam"},
]

AUDIO_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "audio"
STORY_AUDIO_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "story-audio"
INDEX_FILE = AUDIO_DIR / "index.json"


def pick_voice_for_story(story_id: int) -> dict:
    """Deterministic voice selection — same story always gets same voice."""
    return ARABIC_VOICE_POOL[story_id % len(ARABIC_VOICE_POOL)]


class TTSError(Exception):
    pass


class TTSKeyMissing(TTSError):
    pass


class TTSDisabled(TTSError):
    pass


def audio_generation_enabled() -> bool:
    """Return whether new audio generation is enabled.

    Existing cached audio can still be served. New ElevenLabs calls require an
    explicit opt-in while audio work is paused.
    """
    return os.environ.get("ALIF_AUDIO_ENABLED", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _ensure_audio_generation_enabled() -> None:
    if not audio_generation_enabled():
        raise TTSDisabled("Audio generation is disabled. Set ALIF_AUDIO_ENABLED=1 to enable it.")


def elevenlabs_key_configured() -> bool:
    return bool(os.environ.get("ELEVENLABS_API_KEY", ""))


def _get_api_key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY", "")
    if not key:
        raise TTSKeyMissing("ELEVENLABS_API_KEY environment variable is not set")
    return key


def _ensure_audio_dir() -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)


def cache_key_for(text: str, voice_id: str) -> str:
    h = hashlib.sha256(f"{text}|{voice_id}".encode()).hexdigest()
    return h


def get_cached_path(cache_key: str) -> Optional[Path]:
    path = AUDIO_DIR / f"{cache_key}.mp3"
    if path.exists():
        return path
    return None


def _load_index() -> dict:
    if INDEX_FILE.exists():
        return json.loads(INDEX_FILE.read_text())
    return {}


def _save_index(index: dict) -> None:
    _ensure_audio_dir()
    INDEX_FILE.write_text(json.dumps(index, indent=2))


async def list_voices(api_key: Optional[str] = None) -> list[dict]:
    key = api_key or _get_api_key()
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{ELEVENLABS_BASE_URL}/voices",
            headers={"xi-api-key": key},
            timeout=30.0,
        )
    if resp.status_code != 200:
        raise TTSError(f"Failed to list voices: {resp.status_code} - {resp.text}")
    return resp.json()["voices"]


def filter_arabic_compatible_voices(voices: list[dict]) -> list[dict]:
    results = []
    for v in voices:
        if v.get("category") == "premade":
            results.append(v)
            continue
        labels = v.get("labels", {})
        if labels.get("language") == "multilingual":
            results.append(v)
            continue
        accent = (labels.get("accent") or "").lower()
        if "arabic" in accent or "middle eastern" in accent:
            results.append(v)
    return results


def _add_learner_pauses(text: str) -> str:
    """Insert commas between word groups to slow down TTS for learners."""
    words = text.split()
    if len(words) <= 2:
        return text
    # Insert Arabic comma every 2 words
    parts = []
    for i, w in enumerate(words):
        parts.append(w)
        if i < len(words) - 1 and (i + 1) % 2 == 0:
            parts.append("،")
    return " ".join(parts)


async def generate_audio(
    text: str,
    voice_id: str,
    api_key: Optional[str] = None,
    model_id: str = DEFAULT_MODEL,
    voice_settings: Optional[dict] = None,
    slow_mode: bool = False,
) -> bytes:
    _ensure_audio_generation_enabled()
    key = api_key or _get_api_key()
    settings = voice_settings or DEFAULT_VOICE_SETTINGS

    if slow_mode:
        text = _add_learner_pauses(text)

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{ELEVENLABS_BASE_URL}/text-to-speech/{voice_id}",
            headers={
                "xi-api-key": key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json={
                "text": text,
                "model_id": model_id,
                "language_code": "ar",
                "apply_text_normalization": "on",
                "voice_settings": settings,
            },
            timeout=60.0,
        )

    if resp.status_code == 429:
        raise TTSError("ElevenLabs rate limit exceeded. Try again later.")
    if resp.status_code != 200:
        raise TTSError(f"Failed to generate audio: {resp.status_code} - {resp.text}")

    return resp.content


async def generate_and_cache(
    text: str,
    voice_id: str,
    cache_key: Optional[str] = None,
    api_key: Optional[str] = None,
    slow_mode: bool = False,
) -> Path:
    _ensure_audio_dir()
    key = cache_key or cache_key_for(text, voice_id)
    cached = get_cached_path(key)
    if cached:
        return cached

    audio_bytes = await generate_audio(text, voice_id, api_key=api_key, slow_mode=slow_mode)
    path = AUDIO_DIR / f"{key}.mp3"
    path.write_bytes(audio_bytes)
    return path


# Microsoft Edge "Read aloud" neural voice: free, no key. It is an unofficial use of
# that service, so it may stop working; callers treat a failure as "no audio".
FREE_VOICE = "ar-SA-ZariyahNeural"  # chosen by the learner by ear, 2026-12-04
# The default rate was too fast for review (learner, 2026-12-04). At -30% a round-trip
# check (research/voice-comparison-2026-12-04) found consonants crisp and endings kept.
FREE_RATE = "-30%"


def free_cache_key(text: str, voice: str = FREE_VOICE, rate: str = FREE_RATE) -> str:
    return cache_key_for(text, f"edge:{voice}:{rate}")


async def _edge_synthesize(text: str, voice: str, rate: str = FREE_RATE) -> bytes:
    import edge_tts
    chunks = []
    async for chunk in edge_tts.Communicate(text, voice, rate=rate).stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    if not chunks:
        raise TTSError("Free voice returned no audio")
    return b"".join(chunks)


async def free_generate_and_cache(text: str, voice: str = FREE_VOICE, rate: str = FREE_RATE) -> Path:
    """Speech from the free Edge voice, cached by text like ElevenLabs audio. Not gated by ALIF_AUDIO_ENABLED."""
    _ensure_audio_dir()
    key = free_cache_key(text, voice, rate)
    cached = get_cached_path(key)
    if cached:
        return cached
    try:
        audio = await _edge_synthesize(text, voice, rate=rate)
    except TTSError:
        raise
    except Exception as exc:
        raise TTSError(f"Free voice failed: {exc}") from exc
    path = AUDIO_DIR / f"{key}.mp3"
    path.write_bytes(audio)
    return path


# Listening voice (learner's choice by ear, 2026-12-05): Arabic Knight on Eleven v4 for Easy
# Listening and Hear first while ALIF_LISTENING_VOICE=eleven_v4. It is a separate opt-in from
# ALIF_AUDIO_ENABLED. Any failure (credits used up, network) falls back to the free voice, and a
# failure pauses paid calls for LISTENING_PAUSE_S so each card does not wait on a refused request.
LISTENING_VOICE_ID = "G1HOkzin3NMwRHSq60UI"  # Arabic Knight PVC
LISTENING_MODEL = "eleven_v4"
LISTENING_PAUSE_S = 3600
LISTENING_LEAD_SILENCE_MS = 350
_listening_paused_until = 0.0


def ensure_leading_silence(path: Path, lead_ms: int = LISTENING_LEAD_SILENCE_MS) -> Path:
    """Return a cached copy of ``path`` with ``lead_ms`` of silence prepended.

    TTS clips start speaking within 20-50ms of t=0, so iOS/Bluetooth audio wake-up
    clips the first syllable (observed: 47% of tagged listening misses were pos 0).
    Falls back cleanly to ``path`` if ffmpeg is unavailable or the file is not valid audio.
    """
    if lead_ms <= 0 or not path.exists():
        return path
    padded = path.with_name(f"{path.stem}_lead{lead_ms}{path.suffix}")
    if padded.exists() and padded.stat().st_size > 0:
        return padded
    import subprocess
    tmp = path.with_name(f"{path.stem}_lead{lead_ms}.{os.getpid()}.tmp{path.suffix}")
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(path),
                "-af", f"adelay={lead_ms}:all=1",
                "-c:a", "libmp3lame", "-q:a", "2",
                str(tmp),
            ],
            capture_output=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
            os.replace(tmp, padded)
            return padded
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("Leading-silence pad skipped for %s: %s", path.name, exc)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return path


def listening_voice_enabled() -> bool:
    return os.environ.get("ALIF_LISTENING_VOICE", "").strip().lower() == LISTENING_MODEL and elevenlabs_key_configured()


async def listening_generate_and_cache(text: str, rate: str = FREE_RATE) -> Path:
    """Speech for listening practice: the paid listening voice when enabled and working, else the free voice.

    rate is the Edge-style percentage ("-30%"); ElevenLabs gets the same pace as speed 1 + rate/100.
    """
    global _listening_paused_until
    import time as _time
    if listening_voice_enabled():
        speed = round(1 + int(rate.rstrip("%")) / 100, 2)
        key = cache_key_for(text, f"eleven:{LISTENING_VOICE_ID}:{LISTENING_MODEL}:{speed}")
        cached = get_cached_path(key)
        if cached:
            return ensure_leading_silence(cached)
        if _time.time() >= _listening_paused_until:
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        f"{ELEVENLABS_BASE_URL}/text-to-speech/{LISTENING_VOICE_ID}",
                        headers={"xi-api-key": _get_api_key(), "Accept": "audio/mpeg"},
                        json={"text": text, "model_id": LISTENING_MODEL, "language_code": "ar",
                              "voice_settings": {**DEFAULT_VOICE_SETTINGS, "speed": speed}},
                        timeout=60.0,
                    )
                if resp.status_code == 200 and resp.content:
                    _ensure_audio_dir()
                    path = AUDIO_DIR / f"{key}.mp3"
                    path.write_bytes(resp.content)
                    return ensure_leading_silence(path)
                logger.warning("Listening voice refused (%s): %s", resp.status_code, resp.text[:200])
            except httpx.HTTPError as exc:
                logger.warning("Listening voice failed: %s", exc)
            _listening_paused_until = _time.time() + LISTENING_PAUSE_S
    return ensure_leading_silence(await free_generate_and_cache(text, rate=rate))


def update_index(sentence_id: int | str, filename: str) -> None:
    index = _load_index()
    index[str(sentence_id)] = filename
    _save_index(index)


def get_audio_total_size() -> int:
    _ensure_audio_dir()
    return sum(f.stat().st_size for f in AUDIO_DIR.iterdir() if f.suffix == ".mp3")
