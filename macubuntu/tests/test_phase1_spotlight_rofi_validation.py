"""Rofi-mode payload validation (trusted-path trace residual).

The selection payload comes from the local spotlight index via ROFI_INFO.
`open` payloads may only be absolute paths or http(s) URLs (file:// only
inside home); `settings` payloads must be known GNOME panel ids. Anything
else is refused silently (handler returns 0 without spawning).
"""

from __future__ import annotations

import shutil
import subprocess

import pytest

from celina_pkg import spotlight_index as si

@pytest.fixture
def spawned(monkeypatch):
    calls: list[list[str]] = []

    def fake_popen(cmd, **kwargs):
        calls.append(list(cmd))
        return object()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(shutil, "which", lambda name, path=None: f"/usr/bin/{name}")
    return calls


def _run(monkeypatch, info: str) -> int:
    monkeypatch.setenv("ROFI_INFO", info)
    return si._handle_rofi_mode(["selected label"])


def test_open_absolute_path_allowed(spawned, monkeypatch):
    assert _run(monkeypatch, "open:/home/tester/doc.txt") == 0
    assert spawned == [["xdg-open", "/home/tester/doc.txt"]]


def test_open_http_url_allowed(spawned, monkeypatch):
    assert _run(monkeypatch, "open:https://example.com/page") == 0
    assert spawned == [["xdg-open", "https://example.com/page"]]


@pytest.mark.parametrize("payload", [
    "customapp://evil",
    "javascript:alert(1)",
    "ftp://example.com/file",
    "-e",
    "--help",
    "relative/path.txt",
    "/tmp/a\nb",
    "file:///etc/passwd",
    "file://somehost/home/tester/doc.txt",
])
def test_open_unsafe_payloads_refused(spawned, monkeypatch, payload):
    assert _run(monkeypatch, f"open:{payload}") == 0
    assert spawned == []


def test_settings_known_panel_allowed(spawned, monkeypatch):
    assert _run(monkeypatch, "settings:wifi") == 0
    assert spawned == [["gnome-control-center", "wifi"]]


@pytest.mark.parametrize("payload", ["wifi; rm -rf /", "../../etc", "WIFI SHELL", "-x"])
def test_settings_unknown_panel_refused(spawned, monkeypatch, payload):
    assert _run(monkeypatch, f"settings:{payload}") == 0
    assert spawned == []
