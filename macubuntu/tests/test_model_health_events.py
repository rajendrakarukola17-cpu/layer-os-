import asyncio
import hashlib
import sys
import threading

import pytest

from celina_pkg import events, model_health


def test_model_health_missing_empty_and_drift(tmp_path, monkeypatch):
    monkeypatch.setenv("CELINA_MODEL_ROOT", str(tmp_path))
    monkeypatch.setattr(model_health, "inventory", lambda: {"test": "models/test.gguf"})
    assert model_health.check_model("test").status == "missing"
    folder = tmp_path / "models"
    folder.mkdir()
    path = folder / "test.gguf"
    path.write_bytes(b"")
    assert model_health.check_model("test").status == "corrupt"
    path.write_bytes(b"hello")
    unverified = model_health.check_model("test")
    assert unverified.status == "unavailable" and unverified.sha_ok is None
    (folder / "SHA256SUMS.gear0").write_text(hashlib.sha256(b"hello").hexdigest() + "  test.gguf\n")
    local = model_health.check_model("test")
    assert local.sha_ok and local.status == "unavailable"
    path.write_bytes(b"changed")
    assert model_health.check_model("test").status == "corrupt"
    with pytest.raises(KeyError):
        model_health.check_model("unknown")


def test_signed_digest_and_benchmark_honesty(tmp_path, monkeypatch):
    monkeypatch.setenv("CELINA_MODEL_ROOT", str(tmp_path))
    monkeypatch.setattr(model_health, "inventory", lambda: {"test": "models/test.gguf"})
    folder = tmp_path / "models"
    folder.mkdir()
    (folder / "test.gguf").write_bytes(b"model")
    monkeypatch.setattr(
        model_health, "_signed_digests", lambda: {"test.gguf": hashlib.sha256(b"model").hexdigest()}
    )
    assert model_health.check_model("test").status == "ok"
    result = model_health.check_model("test", benchmark=True)
    assert result.status == "unavailable" and result.load_ok is None


def test_events_from_thread_and_unsubscribe():
    async def run():
        queue = events.subscribe()
        thread = threading.Thread(target=events.emit, args=("pipeline.stage", {"stage": "L0"}))
        thread.start()
        thread.join()
        assert await asyncio.wait_for(queue.get(), 1) == {
            "type": "pipeline.stage",
            "payload": {"stage": "L0"},
        }
        events.unsubscribe(queue)
        events.emit("ignored", {})
        await asyncio.sleep(0)
        assert queue.empty()

    asyncio.run(run())


def test_models_dir_prefers_celina_models_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CELINA_MODELS_DIR", str(tmp_path / "weights"))
    monkeypatch.setenv("CELINA_MODEL_ROOT", str(tmp_path / "root"))
    assert model_health._models_dir() == tmp_path / "weights"


def test_models_dir_falls_back_to_model_root(tmp_path, monkeypatch):
    monkeypatch.delenv("CELINA_MODELS_DIR", raising=False)
    monkeypatch.setenv("CELINA_MODEL_ROOT", str(tmp_path))
    assert model_health._models_dir() == tmp_path / "models"


def test_pinned_manifest_sha_is_read_from_the_fifth_element(tmp_path, monkeypatch):
    """MANIFEST rows are 5-tuples; the pinned SHA is index 3, not the revision."""
    monkeypatch.setenv("CELINA_MODELS_DIR", str(tmp_path))
    monkeypatch.setattr(model_health, "inventory", lambda: {"test": "models/test.gguf"})
    (tmp_path / "test.gguf").write_bytes(b"model")
    digest = hashlib.sha256(b"model").hexdigest()
    monkeypatch.setattr(model_health, "_signed_digests", lambda: {})
    monkeypatch.setattr(
        model_health,
        "MANIFEST",
        {"test.gguf": ("repo/name", "test.gguf", "a" * 40, digest, 5)},
    )
    result = model_health.check_model("test")
    assert result.digest_source == "download manifest"
    assert result.sha_ok is True and result.status == "ok"


def test_main_model_option_is_repeatable(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CELINA_MODELS_DIR", str(tmp_path))
    monkeypatch.setattr(
        model_health, "inventory", lambda: {"alpha": "models/a.gguf", "beta": "models/b.gguf"}
    )
    # Both files are absent, so the check honestly reports failure (1).
    assert model_health.main(["--model", "alpha", "--model", "beta", "--json"]) == 1
    import json

    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {"alpha", "beta"}


def test_model_health_subcommand_dispatches(monkeypatch):
    from celina_pkg import __main__ as entry

    seen: list[list[str]] = []
    monkeypatch.setattr(sys, "argv", ["celina", "model-health", "--json"])
    monkeypatch.setattr(model_health, "main", lambda argv: seen.append(list(argv)) or 0)
    with pytest.raises(SystemExit) as exc:
        entry.main()
    assert exc.value.code == 0
    assert seen == [["--json"]]
