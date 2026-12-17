"""Plugin manifest, permissions, registry, lifecycle and installer."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from celina_pkg.plugins.compatibility import is_compatible, version_tuple
from celina_pkg.plugins.discovery import discover
from celina_pkg.plugins.installer import install_plugin
from celina_pkg.plugins.lifecycle import PluginState, next_state
from celina_pkg.plugins.manifest import ManifestError, PluginManifest
from celina_pkg.plugins.permissions import PermissionGate, PluginPermissionError
from celina_pkg.plugins.registry import PluginRegistry

VALID = {
    "id": "example.plugin",
    "version": "1.2.0",
    "capabilities": ["memory.read"],
    "permissions": ["memory.read"],
    "network": False,
    "minimum_celina_version": "4.0",
}


def _write_plugin(root: Path, plugin_id: str = "example.plugin", **overrides) -> Path:
    data = dict(VALID, id=plugin_id, **overrides)
    directory = root / plugin_id
    directory.mkdir(parents=True)
    (directory / "plugin.json").write_text(json.dumps(data), encoding="utf-8")
    (directory / "main.py").write_text("PLUGIN_LOADED = False\n", encoding="utf-8")
    return directory


def test_valid_manifest_roundtrip() -> None:
    manifest = PluginManifest.from_dict(VALID)
    assert manifest.id == "example.plugin"
    assert PluginManifest.from_dict(manifest.to_dict()) == manifest


@pytest.mark.parametrize(
    "bad",
    [
        {"id": "Bad ID"},
        {"version": "one"},
        {"network": "yes"},
        {"capabilities": "memory.read"},
        {"unexpected": 1},
    ],
)
def test_invalid_manifests_rejected(bad) -> None:
    with pytest.raises(ManifestError):
        PluginManifest.from_dict(dict(VALID, **bad))


def test_compatibility() -> None:
    assert version_tuple("4.1") == (4, 1, 0, 0)
    assert is_compatible("4.0", "4.4") is True
    assert is_compatible("4.5", "4.4") is False
    with pytest.raises(ManifestError):
        version_tuple("x.y")


def test_permission_gate_enforces_capabilities_and_network() -> None:
    gate = PermissionGate(granted=frozenset({"memory.read"}), network_allowed=False)
    gate.require("memory.read")
    with pytest.raises(PluginPermissionError):
        gate.require("shell.exec")
    with pytest.raises(PluginPermissionError):
        gate.require_network()


def test_gate_strips_credentials_from_env() -> None:
    gate = PermissionGate(granted=frozenset())
    env = {"PATH": "/usr/bin", "OPENAI_API_KEY": "sk-x", "DB_PASSWORD": "p", "HOME": "/h"}
    clean = gate.sanitized_env(env)
    assert clean == {"PATH": "/usr/bin", "HOME": "/h"}


def test_privileged_requires_host_approval() -> None:
    gate = PermissionGate(granted=frozenset())
    assert gate.request_privileged("apt install", None) is False
    assert gate.request_privileged("apt install", lambda action: action == "apt install") is True
    assert gate.request_privileged("rm -rf", lambda action: False) is False


def test_discovery_ignores_symlinked_dirs(tmp_path) -> None:
    real = _write_plugin(tmp_path / "plugins", "real.plugin")
    link = tmp_path / "plugins" / "link.plugin"
    os.symlink(real, link)
    found = discover(tmp_path / "plugins")
    assert [p.parent.name for p in found] == ["real.plugin"]
    assert discover(tmp_path / "missing") == []


def test_registry_enable_disable_and_independent_removal(tmp_path) -> None:
    _write_plugin(tmp_path, "one.plugin")
    _write_plugin(tmp_path, "two.plugin")
    registry = PluginRegistry()
    assert registry.load_directory(tmp_path) == 2
    gate = registry.enable("one.plugin", celina_version="4.4")
    assert gate.network_allowed is False
    assert registry.get("one.plugin").state is PluginState.ENABLED
    registry.disable("one.plugin")
    assert registry.get("one.plugin").state is PluginState.DISABLED
    registry.enable("one.plugin")
    assert registry.remove("one.plugin") is True
    assert registry.get("one.plugin") is None
    assert registry.get("two.plugin") is not None


def test_registry_refuses_incompatible_plugin(tmp_path) -> None:
    _write_plugin(tmp_path, "future.plugin", minimum_celina_version="9.0")
    registry = PluginRegistry()
    registry.load_directory(tmp_path)
    with pytest.raises(ManifestError, match="needs Celina"):
        registry.enable("future.plugin", celina_version="4.4")


def test_lifecycle_transitions() -> None:
    assert next_state(PluginState.DISCOVERED, "enable") is PluginState.ENABLED
    assert next_state(PluginState.ENABLED, "disable") is PluginState.DISABLED
    assert next_state(PluginState.DISABLED, "remove") is PluginState.REMOVED
    with pytest.raises(ValueError):
        next_state(PluginState.REMOVED, "enable")


def test_installer_copies_validated_plugin(tmp_path) -> None:
    src = _write_plugin(tmp_path / "src", "install.me")
    dest = install_plugin(src, tmp_path / "dest")
    assert (dest / "plugin.json").is_file()
    assert (dest / "main.py").is_file()
    with pytest.raises(FileExistsError):
        install_plugin(src, tmp_path / "dest")


def test_installer_refuses_disallowed_file_and_symlink(tmp_path) -> None:
    src = _write_plugin(tmp_path / "src", "bad.suffix")
    (src / "payload.so").write_bytes(b"\x7fELF")
    with pytest.raises(ManifestError, match="not allowed"):
        install_plugin(src, tmp_path / "dest")

    src2 = _write_plugin(tmp_path / "src2", "bad.link")
    os.symlink("/etc/passwd", src2 / "link.txt")
    with pytest.raises(ManifestError, match="symlink"):
        install_plugin(src2, tmp_path / "dest2")


def test_installer_cleans_staging_dir_on_copy_failure(tmp_path, monkeypatch) -> None:
    from celina_pkg.plugins import installer

    src = _write_plugin(tmp_path / "src", "fail.copy")
    nested = src / "sub" / "deep"
    nested.mkdir(parents=True)
    (nested / "notes.txt").write_text("hi", encoding="utf-8")
    dest_root = tmp_path / "dest"

    orig_copy2 = installer.shutil.copy2
    calls = {"n": 0}

    def flaky_copy2(s, d):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise OSError("disk full")
        return orig_copy2(s, d)

    monkeypatch.setattr(installer.shutil, "copy2", flaky_copy2)
    with pytest.raises(OSError, match="disk full"):
        install_plugin(src, dest_root)
    assert list(dest_root.iterdir()) == []
