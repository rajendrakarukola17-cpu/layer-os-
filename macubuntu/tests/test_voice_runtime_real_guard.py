"""Runtime ASR must never present fixture transcripts as user speech."""

from pathlib import Path

import pytest

from celina_pkg import voice, voice_backends


@pytest.fixture
def simulated_recording(tmp_path, monkeypatch):
    wav = tmp_path / "sample.wav"
    wav.write_bytes(b"NOT-REAL-SPEECH-PHASE2-TEST")
    monkeypatch.setattr(voice, "stop_speaking", lambda: None)
    monkeypatch.setattr(voice, "record_until_silence", lambda on_status=None: (str(wav), None))
    return wav


def test_missing_real_asr_uses_faster_whisper_not_fixture(simulated_recording, monkeypatch):
    def unavailable():
        raise voice_backends.ModelNotAvailable("simulated missing model")

    monkeypatch.delenv("CELINA_MOCK_VOICE", raising=False)
    monkeypatch.setattr(voice_backends, "RealSenseVoiceBackend", unavailable)
    calls = []

    def fallback(path, lang_hint=None):
        calls.append((Path(path), lang_hint))
        return "real fallback transcript", "en", None

    monkeypatch.setattr(voice, "transcribe_in_subprocess", fallback)
    assert voice.listen_and_transcribe(lang_hint="en") == ("real fallback transcript", None)
    assert calls == [(simulated_recording, "en")]
    assert not simulated_recording.exists()


def test_unavailable_fallback_does_not_return_fixture(simulated_recording, monkeypatch):
    monkeypatch.setenv("CELINA_MOCK_VOICE", "1")
    monkeypatch.setattr(
        voice,
        "transcribe_in_subprocess",
        lambda *args, **kwargs: ("", "en", "No real speech model available"),
    )
    assert voice.listen_and_transcribe() == ("", "No real speech model available")
    assert not simulated_recording.exists()


def test_real_backend_transcription_still_used(simulated_recording, monkeypatch):
    class RealBackend:
        def is_real(self):
            return True

        def transcribe(self, audio):
            assert audio == b"NOT-REAL-SPEECH-PHASE2-TEST"
            return {"text": "hello", "language": "en", "emotion": "<|HAPPY|>", "events": []}

    monkeypatch.setattr(voice_backends, "get_asr_backend", lambda: RealBackend())
    monkeypatch.setattr(
        voice,
        "transcribe_in_subprocess",
        lambda *args, **kwargs: pytest.fail("unexpected fallback"),
    )
    assert voice.listen_and_transcribe() == ("hello", None)
    assert voice.last_user_emotion() == "<|HAPPY|>"
    assert not simulated_recording.exists()


def test_mock_transcription_requires_explicit_test_opt_in(monkeypatch):
    monkeypatch.setenv("CELINA_MOCK_VOICE", "1")
    with pytest.raises(voice_backends.ModelNotAvailable):
        voice.transcribe_with_emotion(b"sample audio")
    result = voice.transcribe_with_emotion(b"sample audio", allow_mock=True)
    assert set(result) == {"text", "language", "emotion", "events"}
