"""MCP media_generate_image input validation (fake sd binary only).

RPC-supplied width/height/steps must be clamped/errored before the
stable-diffusion argv is built; prompt/output handling already
server-controlled (output path generated server-side, binary must
pre-exist locally — never auto-downloaded).
"""
import json
import types

from celina_pkg import mcp_media_ondemand as media


def _setup(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(media, "_resolve_sd_binary", lambda: "/fake/sd-cli")
    monkeypatch.setattr(
        media,
        "_get_tier_resolution",
        lambda: {"width": 512, "height": 512},
    )
    monkeypatch.setattr(media, "_ensure_output_dir", lambda: tmp_path)

    def _fake_run(argv, **kwargs):
        calls.append(argv)
        return types.SimpleNamespace(stdout="", stderr="", returncode=0)

    monkeypatch.setattr(media.subprocess, "run", _fake_run)
    return calls


def _error_text(result):
    return json.loads(result["content"][0]["text"])


def test_media_non_numeric_dimensions_error_without_running(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path)
    result = media.handle_tools_call(
        "media_generate_image", {"prompt": "a cat", "width": "wide"}
    )
    assert calls == []
    assert "integers" in _error_text(result)["error"]


def test_media_dimensions_and_steps_are_clamped(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path)
    media.handle_tools_call(
        "media_generate_image",
        {"prompt": "a cat", "width": -5, "height": 99999, "steps": 10**9},
    )
    assert len(calls) == 1
    argv = calls[0]
    assert argv[argv.index("--width") + 1] == "64"
    assert argv[argv.index("--height") + 1] == "512"
    assert argv[argv.index("--steps") + 1] == "150"
    # Output path stays server-generated under the ensured output dir.
    out = argv[argv.index("--output") + 1]
    assert out.startswith(str(tmp_path))


def test_media_zero_steps_clamped_to_one(monkeypatch, tmp_path):
    calls = _setup(monkeypatch, tmp_path)
    media.handle_tools_call("media_generate_image", {"prompt": "a cat", "steps": 0})
    argv = calls[0]
    assert argv[argv.index("--steps") + 1] == "1"
