# Phase 1: model directory and installed-layout investigation

This describes selected source behavior, not model provenance, a complete model inventory, or a deployment certification. No real model was downloaded, moved, or checked as part of this investigation.

## Paths verified in disposable layouts

For `gear0.py`, `gear05.py`, `voice_backends.py`, and the `download_models` CLI, the legacy default is calculated from `Path(__file__).resolve().parents[4] / "models"`. With the repository's normal checkout layout this is `<repository>/models`. With the current installer copying `celina_pkg` to `~/.local/share/celina/app/celina_pkg`, it becomes `~/.local/models` — not the checkout's models directory, `app/models`, or `~/.cache/celina/models`. Symlinks and different deployment layouts can produce other locations.

The four selected components now respect an explicit `CELINA_MODELS_DIR`; an explicit downloader `--models-dir` takes precedence over that environment variable. Voice backend constructor arguments for model and executable take precedence over their defaults. These settings do not change or migrate the historical default. `Path` preserves the existing Gear 0 semantics for this variable: values are not automatically `~`-expanded, and empty or relative values resolve relative to the process working directory when used. Prefer an absolute, deliberate path. Model directory constants are selected at module import; changing the environment later does not reconfigure an already imported runtime.

This is not a global model-path consolidation: for example, `model_health.py`
prefers `CELINA_MODELS_DIR` and otherwise falls back to
`<CELINA_MODEL_ROOT>/models`, and `llama_server.model_candidates` has its own
candidate and fallback behavior. Configure the relevant service environment explicitly, and independently check the path each consumer and diagnostic actually uses. A shell environment variable does not automatically reach an already running user service.

## Voice runtime remains unresolved

`voice_backends.py` also calculates its default executable and test-fixture locations relative to the presumed checkout root. In the current installed layout, this points at `~/.local/macubuntu/ops/bin` and `~/.local/macubuntu/tests/fixtures`, respectively; the Celina installer does not publish those trees. The mere presence of an executable and model file is not proof that either is authentic, compatible, or functional. Do not assume the model-directory override fixes the executable path, fixtures, real-time audio, real ASR/TTS behavior, or model supply-chain integrity. Many model manifest URLs and hashes remain unverified; the downloader's default refusal of unpinned models is unchanged.

Before changing default locations or enabling real voice by default, inventory the active deployment and existing files with operator consent, verify authentic model and runtime artifacts and their licenses, decide service configuration, test explicit override precedence and installed layouts, and exercise the audio pipeline in a disposable target environment. Do not silently copy, overwrite, or merge existing files.

`tests/test_model_directory_phase1.py` uses copied source and installed-layout fixture packages and stubs the downloader; it does not run model binaries or establish runtime readiness.
