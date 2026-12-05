import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.services.tts import (
    AUDIO_DIR,
    TTSDisabled,
    TTSError,
    TTSKeyMissing,
    _get_api_key,
    audio_generation_enabled,
    cache_key_for,
    filter_arabic_compatible_voices,
    generate_and_cache,
    generate_audio,
    list_voices,
    update_index,
)


SAMPLE_VOICES = [
    {
        "voice_id": "abc123",
        "name": "Sarah",
        "category": "premade",
        "labels": {"accent": "american", "language": "en"},
    },
    {
        "voice_id": "def456",
        "name": "Custom Voice",
        "category": "cloned",
        "labels": {"language": "multilingual"},
    },
    {
        "voice_id": "ghi789",
        "name": "Arabic Speaker",
        "category": "cloned",
        "labels": {"accent": "Arabic"},
    },
    {
        "voice_id": "jkl012",
        "name": "Random Clone",
        "category": "cloned",
        "labels": {"accent": "french"},
    },
]

FAKE_MP3 = b"\xff\xfb\x90\x00" + b"\x00" * 100


@pytest.fixture(autouse=True)
def _enable_audio_for_tts_tests(monkeypatch):
    monkeypatch.setenv("ALIF_AUDIO_ENABLED", "1")


def _mock_async_client(method: str, mock_resp: httpx.Response):
    """Create a patched httpx.AsyncClient context manager returning mock_resp."""
    mock_client = AsyncMock()
    setattr(mock_client, method, AsyncMock(return_value=mock_resp))
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    return mock_client


class TestGetApiKey:
    def test_returns_key_when_set(self, monkeypatch):
        monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key-123")
        assert _get_api_key() == "test-key-123"

    def test_raises_when_missing(self, monkeypatch):
        monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
        with pytest.raises(TTSKeyMissing):
            _get_api_key()

    def test_raises_when_empty(self, monkeypatch):
        monkeypatch.setenv("ELEVENLABS_API_KEY", "")
        with pytest.raises(TTSKeyMissing):
            _get_api_key()


class TestCacheKey:
    def test_deterministic(self):
        k1 = cache_key_for("hello", "voice1")
        k2 = cache_key_for("hello", "voice1")
        assert k1 == k2

    def test_differs_for_different_text(self):
        k1 = cache_key_for("hello", "voice1")
        k2 = cache_key_for("world", "voice1")
        assert k1 != k2

    def test_differs_for_different_voice(self):
        k1 = cache_key_for("hello", "voice1")
        k2 = cache_key_for("hello", "voice2")
        assert k1 != k2

    def test_is_hex_string(self):
        k = cache_key_for("test", "v")
        assert all(c in "0123456789abcdef" for c in k)
        assert len(k) == 64


class TestFilterArabicVoices:
    def test_includes_premade(self):
        result = filter_arabic_compatible_voices(SAMPLE_VOICES)
        names = [v["name"] for v in result]
        assert "Sarah" in names

    def test_includes_multilingual(self):
        result = filter_arabic_compatible_voices(SAMPLE_VOICES)
        names = [v["name"] for v in result]
        assert "Custom Voice" in names

    def test_includes_arabic_accent(self):
        result = filter_arabic_compatible_voices(SAMPLE_VOICES)
        names = [v["name"] for v in result]
        assert "Arabic Speaker" in names

    def test_excludes_unrelated_clone(self):
        result = filter_arabic_compatible_voices(SAMPLE_VOICES)
        names = [v["name"] for v in result]
        assert "Random Clone" not in names


class TestListVoices:
    def test_success(self):
        mock_resp = httpx.Response(
            200,
            json={"voices": SAMPLE_VOICES},
            request=httpx.Request("GET", "https://api.elevenlabs.io/v1/voices"),
        )
        with patch("app.services.tts.httpx.AsyncClient") as mock_cls:
            mock_client = _mock_async_client("get", mock_resp)
            mock_cls.return_value = mock_client

            voices = asyncio.run(list_voices(api_key="test-key"))

        assert len(voices) == 4
        mock_client.get.assert_called_once()
        call_kwargs = mock_client.get.call_args
        assert call_kwargs[1]["headers"]["xi-api-key"] == "test-key"

    def test_api_error(self):
        mock_resp = httpx.Response(
            401,
            text="Unauthorized",
            request=httpx.Request("GET", "https://api.elevenlabs.io/v1/voices"),
        )
        with patch("app.services.tts.httpx.AsyncClient") as mock_cls:
            mock_cls.return_value = _mock_async_client("get", mock_resp)

            with pytest.raises(TTSError, match="401"):
                asyncio.run(list_voices(api_key="bad-key"))


class TestGenerateAudio:
    def test_disabled_by_default(self, monkeypatch):
        monkeypatch.delenv("ALIF_AUDIO_ENABLED", raising=False)

        assert not audio_generation_enabled()
        with pytest.raises(TTSDisabled):
            asyncio.run(generate_audio("مرحبا", "voice1", api_key="test-key"))

    def test_success(self):
        mock_resp = httpx.Response(
            200,
            content=FAKE_MP3,
            request=httpx.Request("POST", "https://api.elevenlabs.io/v1/text-to-speech/voice1"),
        )
        with patch("app.services.tts.httpx.AsyncClient") as mock_cls:
            mock_client = _mock_async_client("post", mock_resp)
            mock_cls.return_value = mock_client

            audio = asyncio.run(generate_audio("مرحبا", "voice1", api_key="test-key"))

        assert audio == FAKE_MP3
        call_kwargs = mock_client.post.call_args
        body = call_kwargs[1]["json"]
        assert body["text"] == "مرحبا"
        assert body["model_id"] == "eleven_multilingual_v2"
        assert body["voice_settings"]["stability"] == 0.85

    def test_rate_limit(self):
        mock_resp = httpx.Response(
            429,
            text="Rate limit exceeded",
            request=httpx.Request("POST", "https://api.elevenlabs.io/v1/text-to-speech/voice1"),
        )
        with patch("app.services.tts.httpx.AsyncClient") as mock_cls:
            mock_cls.return_value = _mock_async_client("post", mock_resp)

            with pytest.raises(TTSError, match="rate limit"):
                asyncio.run(generate_audio("مرحبا", "voice1", api_key="test-key"))

    def test_api_error(self):
        mock_resp = httpx.Response(
            500,
            text="Internal error",
            request=httpx.Request("POST", "https://api.elevenlabs.io/v1/text-to-speech/voice1"),
        )
        with patch("app.services.tts.httpx.AsyncClient") as mock_cls:
            mock_cls.return_value = _mock_async_client("post", mock_resp)

            with pytest.raises(TTSError, match="500"):
                asyncio.run(generate_audio("مرحبا", "voice1", api_key="test-key"))


class TestGenerateAndCache:
    def test_caches_new_audio(self, tmp_path, monkeypatch):
        monkeypatch.setattr("app.services.tts.AUDIO_DIR", tmp_path)

        mock_resp = httpx.Response(
            200,
            content=FAKE_MP3,
            request=httpx.Request("POST", "https://api.elevenlabs.io/v1/text-to-speech/voice1"),
        )
        with patch("app.services.tts.httpx.AsyncClient") as mock_cls:
            mock_cls.return_value = _mock_async_client("post", mock_resp)

            path = asyncio.run(generate_and_cache("مرحبا", "voice1", api_key="test-key"))

        assert path.exists()
        assert path.read_bytes() == FAKE_MP3
        assert path.suffix == ".mp3"

    def test_returns_cached_without_api_call(self, tmp_path, monkeypatch):
        monkeypatch.setattr("app.services.tts.AUDIO_DIR", tmp_path)

        key = cache_key_for("مرحبا", "voice1")
        cached_file = tmp_path / f"{key}.mp3"
        cached_file.write_bytes(FAKE_MP3)

        with patch("app.services.tts.generate_audio") as mock_gen:
            path = asyncio.run(generate_and_cache("مرحبا", "voice1", api_key="test-key"))

        mock_gen.assert_not_called()
        assert path == cached_file


class TestUpdateIndex:
    def test_creates_index(self, tmp_path, monkeypatch):
        monkeypatch.setattr("app.services.tts.AUDIO_DIR", tmp_path)
        monkeypatch.setattr("app.services.tts.INDEX_FILE", tmp_path / "index.json")

        update_index(42, "abc123.mp3")

        index = json.loads((tmp_path / "index.json").read_text())
        assert index["42"] == "abc123.mp3"

    def test_appends_to_existing(self, tmp_path, monkeypatch):
        index_file = tmp_path / "index.json"
        index_file.write_text(json.dumps({"1": "old.mp3"}))
        monkeypatch.setattr("app.services.tts.AUDIO_DIR", tmp_path)
        monkeypatch.setattr("app.services.tts.INDEX_FILE", index_file)

        update_index(2, "new.mp3")

        index = json.loads(index_file.read_text())
        assert index["1"] == "old.mp3"
        assert index["2"] == "new.mp3"


class TestSpeakVoiceChoice:
    """/api/tts/speak must give audio while ElevenLabs is off, without spending on it."""

    @pytest.fixture
    def audio_dir(self, tmp_path, monkeypatch):
        import app.services.tts as tts_mod
        monkeypatch.setattr(tts_mod, "AUDIO_DIR", tmp_path)
        return tmp_path

    def test_free_voice_when_elevenlabs_disabled(self, client, audio_dir, monkeypatch):
        monkeypatch.delenv("ALIF_AUDIO_ENABLED", raising=False)
        paid = AsyncMock(side_effect=AssertionError("ElevenLabs must not be called"))
        with patch("app.services.tts._edge_synthesize", AsyncMock(return_value=b"edge-mp3")) as edge, \
             patch("app.services.tts.generate_audio", paid):
            resp = client.get("/api/tts/speak/ذَهَبَ الْوَلَدُ")
            again = client.get("/api/tts/speak/ذَهَبَ الْوَلَدُ")
        assert resp.status_code == 200 and resp.content == b"edge-mp3"
        assert again.content == b"edge-mp3"
        assert edge.await_count == 1  # second request served from the cache

    def test_cached_elevenlabs_audio_wins_over_free_voice(self, client, audio_dir, monkeypatch):
        from app.services.tts import DEFAULT_VOICE_ID
        monkeypatch.delenv("ALIF_AUDIO_ENABLED", raising=False)
        text = "كَتَبَ"
        (audio_dir / f"{cache_key_for(text, DEFAULT_VOICE_ID)}.mp3").write_bytes(b"paid-mp3")
        with patch("app.services.tts._edge_synthesize", AsyncMock(side_effect=AssertionError("no free call"))):
            resp = client.get(f"/api/tts/speak/{text}")
        assert resp.content == b"paid-mp3"

    def test_free_voice_failure_is_502(self, client, audio_dir, monkeypatch):
        monkeypatch.delenv("ALIF_AUDIO_ENABLED", raising=False)
        with patch("app.services.tts._edge_synthesize", AsyncMock(side_effect=TTSError("down"))):
            resp = client.get("/api/tts/speak/كَتَبَ")
        assert resp.status_code == 502


class TestListeningVoice:
    """Easy Listening and Hear first use the paid listening voice when opted in, else the free voice."""

    @pytest.fixture
    def audio_dir(self, tmp_path, monkeypatch):
        import app.services.tts as tts_mod
        monkeypatch.setattr(tts_mod, "AUDIO_DIR", tmp_path)
        monkeypatch.setattr(tts_mod, "_listening_paused_until", 0.0)
        monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
        return tmp_path

    def _resp(self, status, content=b""):
        import httpx
        return httpx.Response(status, content=content, request=httpx.Request("POST", "https://api.elevenlabs.io"))

    def test_paid_voice_at_matching_speed_and_cached(self, audio_dir, monkeypatch):
        import asyncio
        from app.services.tts import listening_generate_and_cache
        monkeypatch.setenv("ALIF_LISTENING_VOICE", "eleven_v4")
        post = AsyncMock(return_value=self._resp(200, b"v4-mp3"))
        with patch("httpx.AsyncClient.post", post), \
             patch("app.services.tts._edge_synthesize", AsyncMock(side_effect=AssertionError("no free call"))):
            first = asyncio.run(listening_generate_and_cache("ذَهَبَ الْوَلَدْ", rate="-30%"))
            again = asyncio.run(listening_generate_and_cache("ذَهَبَ الْوَلَدْ", rate="-30%"))
        assert first.read_bytes() == b"v4-mp3" and again == first and post.await_count == 1
        body = post.await_args.kwargs["json"]
        assert body["model_id"] == "eleven_v4" and body["voice_settings"]["speed"] == 0.7

    def test_refusal_falls_back_to_free_voice_and_pauses_paid_calls(self, audio_dir, monkeypatch):
        import asyncio
        from app.services.tts import listening_generate_and_cache
        monkeypatch.setenv("ALIF_LISTENING_VOICE", "eleven_v4")
        post = AsyncMock(return_value=self._resp(401, b'{"detail":"quota_exceeded"}'))
        with patch("httpx.AsyncClient.post", post), \
             patch("app.services.tts._edge_synthesize", AsyncMock(return_value=b"edge-mp3")):
            a = asyncio.run(listening_generate_and_cache("كَتَبَ الْوَلَدْ"))
            b = asyncio.run(listening_generate_and_cache("قَرَأَ الْوَلَدْ"))
        assert a.read_bytes() == b"edge-mp3" and b.read_bytes() == b"edge-mp3"
        assert post.await_count == 1  # the second card did not wait on another refused call

    def test_free_voice_when_not_opted_in(self, audio_dir, monkeypatch):
        import asyncio
        from app.services.tts import listening_generate_and_cache
        monkeypatch.delenv("ALIF_LISTENING_VOICE", raising=False)
        with patch("httpx.AsyncClient.post", AsyncMock(side_effect=AssertionError("no paid call"))), \
             patch("app.services.tts._edge_synthesize", AsyncMock(return_value=b"edge-mp3")):
            assert asyncio.run(listening_generate_and_cache("كَتَبَ الْوَلَدْ")).read_bytes() == b"edge-mp3"
