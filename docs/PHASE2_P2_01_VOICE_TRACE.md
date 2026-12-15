# Phase 2 — P2-01 voice trace (read-only investigation, 2026-12-10)

Status: **read-only trace complete — no microphone used, no models
downloaded, no live services run, no code changed.** Scope: real vs
mock ASR/TTS paths, asset locations, fallback behavior, install order,
consent surfaces, and existing test coverage. Sources:
`celina_pkg/voice.py`, `celina_pkg/voice_backends.py`,
`celina_pkg/gear0_voice.py` (skimmed for ONNX scope), stages 60/70,
ops registry leads. Phase 1 blockers remain visible (G07 assets absent,
mock ≠ real speech — guard verified below).

## Backend map (verified by reading)

| Path | Implementation | Gate to “real” |
|---|---|---|
| ASR primary | `RealSenseVoiceBackend` (`voice_backends.py:363`): FunASR GGUF binary `ops/bin/llama-funasr-sensevoice` + model `sensevoice-small-q8_0.gguf`, child env allowlisted, 120 s timeout, JSON contract | `_require_voice_files`: binary+model exist, binary executable |
| ASR fallback | faster-whisper worker (`voice.py:1206,1699`, `WhisperModel(config.WHISPER_MODEL, cpu/int8)`) | package importable; **first use may download model files from HF** (library behaviour — no consent gate found in code) |
| ASR mock | `MockASRBackend`: fixture JSON picked by audio-hash | `is_real() == False` |
| TTS primary | `RealSvaraBackend` (`voice_backends.py:426`): `ops/bin/svara-tts` + `svara-tts-v1.gguf`, emotion tag appended to text | same file/exec gate |
| TTS chain | Kokoro (hash-verified ONNX in `VOICES_DIR`, opt-in EN/HI) → Piper (hash-verified per-lang models) → espeak-ng | per-file `verify_model_hash` lock checks (`voice.py:605-636`) |
| TTS mock | `MockTTSBackend`: deterministic sine WAV, pitch encodes emotion | `is_real() == False`; **never played** by `_try_speak_svara` (returns False for mocks by design, `voice.py:730-742`) |

Selection (`select_backends`, `voice_backends.py:520`): `CELINA_MOCK_VOICE=1`
forces mocks; otherwise real-if-constructible else mock with the reason
string retained (`BackendSelection.summary()` + `log_backend_selection`
to logger/telemetry). **Verified absent today:** both binaries and both
GGUF models do not exist in this tree (`ops/bin/` listing, `models/`
listing) — so real backends cannot construct, selection necessarily
falls back to mocks, and every real-audio claim is **blocked on assets
(G07), not on code paths**.

## Truthfulness guards (the core P2-01 question — verified)

- **ASR:** `transcribe_with_emotion(allow_mock=False)` (default) raises
  `ModelNotAvailable` when the selected backend is not real
  (`voice.py:1584-85`) — fixture transcripts cannot be treated as user
  speech on the normal path; `allow_mock=True` is an explicit test-only
  opt-in, used only by tests. `listen_and_transcribe` catches the raise
  and falls through to the real faster-whisper subprocess path (a real
  backend attempt, not a mock) — failure there returns `(text, err)`
  honestly, emotion resets to neutral.
- **TTS:** mock backend is never played (`_try_speak_svara` returns
  False for non-real backends); playback chains real Kokoro/Piper/espeak
  only. `speak_text` is gated by `config.SPEAK_ENABLED`.
- **Emotion bridge:** `_LAST_USER_EMOTION` set only from real
  transcription results; mock round-trip tests exercise the interface
  via `allow_mock=True` explicitly.

## Install order & asset gap (finding)

Stage 70’s voice step (opt-in `ENABLE_VOICE_PIPELINE_UPGRADE`, default
off) pip-installs Kokoro-path dependencies into the Celina venv under
lock and checks for local Kokoro files — it installs **neither**
SenseVoice/Svara binaries **nor** their GGUF models, and no other
installer path in-tree provides them (`install_llama_cpp.sh` is the
llama.cpp installer, a different artifact). Consequence: even a
correctly installed system today cannot select a real ASR/TTS backend
through `voice_backends` — the “real” classes are written but
unprovisioned. Piper/Kokoro model files are likewise absent locally
(hash-verified lookup paths exist; files do not).

## Consent / privacy surfaces (observed, none exercised)

- No in-code microphone consent prompt exists in `voice.py`: capture
  (`record_until_silence`, sounddevice imports at :1090/:1640) starts
  when the caller invokes listen paths (wake-word/UI-driven). OS-level
  PipeWire permissions are outside this code.
- Faster-whisper first use can fetch model files from the network
  (library default) — a network-egress moment with no in-code consent
  gate found. Flagged for the P2-00 cloud/network contract decision;
  not executed here.
- Child processes for real backends run with an allowlisted env
  (`_child_env`, delegating to `landlock_policy.scrubbed_child_env`) —
  secret-leak hygiene verified by reading.

## Existing test coverage (all fixture/mock — no real audio anywhere)

`test_voice_runtime_real_guard.py` (guard raises; mock only via opt-in),
`test_sensevoice_mock.py` / `test_svara_mock.py` (timeout → honest
`ModelNotAvailable`), `test_emotion_roundtrip.py` (allow_mock round-trip),
`test_voice_backend_select.py` (selection logic), router voice-bridge
tests (mocked transcribe). No test captures microphone input, loads a
real model, or plays audio — by design in this environment.

## Remaining verification (needs P2 assets + hardware, VM plan V13)

Pinned SenseVoice/Svara/Piper/Kokoro assets (G07) → real transcription
accuracy + emotion on EN/TE/HI fixtures with known transcripts → TTS
intelligibility/en-tag prosody → install-order drill on VM (stage 70
opt-in + asset placement + first-use network behaviour decision) →
mic consent/permission UX review. Until then voice status is:
**guard implemented, real path blocked, mock path honest.**
