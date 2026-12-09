"""Model path selection in disposable source and installed layouts; no downloads."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

PACKAGE = Path(__file__).resolve().parents[1] / "features/celina/celina_pkg"


@pytest.mark.parametrize("layout", ["checkout", "installed"])
@pytest.mark.parametrize("with_override", [False, True])
def test_consumer_and_downloader_paths_agree(tmp_path: Path, layout, with_override):
    home = tmp_path / "home"
    home.mkdir()
    if layout == "checkout":
        repo = tmp_path / "repo"
        app = repo / "macubuntu/features/celina"
        default = repo / "models"
    else:
        app = home / ".local/share/celina/app"
        # Existing installed-layout behavior; this test does not approve it as
        # a future default or move any existing files.
        default = home / ".local/models"
    app.mkdir(parents=True)
    shutil.copytree(PACKAGE, app / "celina_pkg", ignore=shutil.ignore_patterns("__pycache__"))
    override = tmp_path / "operator model folder"
    env = dict(os.environ, HOME=str(home), PYTHONPATH=str(app), PYTHONDONTWRITEBYTECODE="1")
    env.pop("CELINA_MODELS_DIR", None)
    if with_override:
        env["CELINA_MODELS_DIR"] = str(override)
    script = """
import json
from celina_pkg import gear0, gear05, voice_backends, download_models
seen = {}
def fake_download(directory, **kwargs):
    seen['downloader'] = str(directory)
    return 0
download_models.download_all = fake_download
download_models.main([])
print(json.dumps({'gear0': str(gear0.MODELS_DIR), 'gear05': str(gear05.MODELS_DIR),
                  'voice': str(voice_backends.MODELS_DIR), **seen}))
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    paths = json.loads(result.stdout)
    expected = str(override if with_override else default)
    assert paths == {name: expected for name in ("gear0", "gear05", "voice", "downloader")}
    assert not override.exists()
    assert not default.exists()


def test_downloader_cli_path_wins_over_environment(tmp_path: Path, monkeypatch):
    from celina_pkg import download_models

    seen = {}
    monkeypatch.setenv("CELINA_MODELS_DIR", str(tmp_path / "env"))

    def fake_download(directory, **kwargs):
        seen["path"] = directory
        return 0

    monkeypatch.setattr(download_models, "download_all", fake_download)
    chosen = tmp_path / "explicit"
    assert download_models.main(["--models-dir", str(chosen)]) == 0
    assert seen["path"] == chosen
    assert not chosen.exists()


@pytest.mark.parametrize("backend", ["RealSenseVoiceBackend", "RealSvaraBackend"])
def test_explicit_voice_constructor_paths_override_model_directory(tmp_path, monkeypatch, backend):
    from celina_pkg import voice_backends

    monkeypatch.setattr(voice_backends, "MODELS_DIR", tmp_path / "other-models")
    model = tmp_path / "chosen-model.gguf"
    binary = tmp_path / "chosen-runtime"
    model.write_bytes(b"fixture")
    binary.write_text("fixture")
    binary.chmod(0o755)
    instance = getattr(voice_backends, backend)(model_path=model, binary=binary)
    assert instance.model_path == model
    assert instance.binary == binary
