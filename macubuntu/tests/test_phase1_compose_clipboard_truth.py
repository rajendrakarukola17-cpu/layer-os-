"""Messaging and clipboard outcomes with fake approval and backends only."""
from types import SimpleNamespace

import pytest

from celina_pkg import approval, tools
from celina_pkg.tools import clipboard, files, process


@pytest.fixture
def approved(monkeypatch):
    """Simulated one-use approval; not a real broker or production grant."""
    issued = []
    def request(tool, args, callback, **_kwargs):
        issued.append((tool, dict(args)))
        return "fixture-token", None
    def consume(token, tool, args):
        assert token == "fixture-token" and issued[-1] == (tool, args)
        return True, ""
    monkeypatch.setattr(approval, "request_bound_approval", request)
    monkeypatch.setattr(approval, "verify_and_consume", consume)
    return issued


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
@pytest.mark.parametrize("channel", ["whatsapp", "email", "telegram", "other"])
def test_clipboard_broker_denial_never_claims_success_or_launches(monkeypatch, approved, module, channel):
    calls = []
    # clipboard's real gate is not patched open. Only dependency discovery is fake.
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/wl-copy")
    monkeypatch.setattr(module, "launch_detached", lambda cmd: calls.append("launch") or True)
    monkeypatch.setattr(module, "open_application", lambda name: calls.append("app") or "opened")
    monkeypatch.setattr(module.subprocess if module is tools else clipboard.subprocess,
                        "run", lambda *a, **kw: pytest.fail("real clipboard process invoked"))
    result = module.compose_message(channel, "fixture-recipient", "fixture-secret")
    assert "not composed" in result.lower() or result.startswith("Denied:")
    assert "fixture-secret" not in result
    assert calls == []
    assert approved[-1][0] == "compose_message"


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_missing_clipboard_prevents_launch_and_false_success(monkeypatch, approved, module):
    calls = []
    clipboard_module = clipboard if module is files else tools
    monkeypatch.setattr(clipboard_module, "_broker_owned_system_executor_available", lambda: True)
    monkeypatch.setattr(module.shutil, "which", lambda *_: None)
    monkeypatch.setattr(module, "launch_detached", lambda *_: calls.append("launch") or True)
    result = module.compose_message("email", "fixture", "fixture-secret")
    assert "not composed" in result.lower() or result.startswith("Denied:")
    assert "fixture-secret" not in result and calls == []


@pytest.mark.parametrize("module", [clipboard, tools], ids=["direct", "exported"])
@pytest.mark.parametrize("returncode", [1, 17, -9, None])
def test_failed_clipboard_command_never_claims_success(monkeypatch, module, returncode):
    monkeypatch.setattr(module, "_broker_owned_system_executor_available", lambda: True)
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/wl-copy")
    monkeypatch.setattr(module.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=returncode))
    result = module.set_clipboard("fixture-secret")
    assert result.lower().startswith("error")
    assert "fixture-secret" not in result


@pytest.mark.parametrize("module", [clipboard, tools], ids=["direct", "exported"])
def test_successful_clipboard_command_preserves_public_result(monkeypatch, module):
    monkeypatch.setattr(module, "_broker_owned_system_executor_available", lambda: True)
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/wl-copy")
    monkeypatch.setattr(module.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0))
    assert module.set_clipboard("fixture") == "Copied text to clipboard."


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
@pytest.mark.parametrize("channel", ["whatsapp", "email", "telegram"])
def test_failed_launcher_does_not_report_opened(monkeypatch, approved, module, channel):
    monkeypatch.setattr(module, "set_clipboard", lambda _: "Copied text to clipboard.")
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/wl-copy")
    monkeypatch.setattr(module, "launch_detached", lambda *_: False)
    result = module.compose_message(channel, "fixture", "fixture-secret")
    assert "could not" in result.lower() or "failed" in result.lower()
    assert "clipboard" in result.lower() and "fixture-secret" not in result


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_bound_approval_denial_precedes_any_backend(monkeypatch, module):
    monkeypatch.setattr(approval, "request_bound_approval", lambda *a, **kw: (None, "Denied: fixture"))
    monkeypatch.setattr(module.shutil, "which", lambda *_: pytest.fail("dependency probed"))
    monkeypatch.setattr(module, "set_clipboard", lambda *_: pytest.fail("clipboard called"))
    monkeypatch.setattr(module, "launch_detached", lambda *_: pytest.fail("launcher called"))
    assert module.compose_message("email", "fixture", "fixture-secret").startswith("Denied:")


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
@pytest.mark.parametrize("channel", ["whatsapp", "email", "telegram"])
def test_fake_success_reports_request_not_delivery(monkeypatch, approved, module, channel):
    launches = []
    monkeypatch.setattr(module, "set_clipboard", lambda _: "Copied text to clipboard.")
    monkeypatch.setattr(module, "launch_detached", lambda cmd: launches.append(cmd) or True)
    result = module.compose_message(channel, "fixture-recipient", "fixture-secret")
    assert len(launches) == 1 and launches[0][0] == "xdg-open"
    assert "requested" in result.lower() and "unverified" in result.lower()
    assert "clipboard" in result.lower() and "fixture-secret" not in result


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_copy_exception_never_launches_or_leaks_text(monkeypatch, approved, module):
    def fail(_):
        raise RuntimeError("fixture-secret")
    monkeypatch.setattr(module, "set_clipboard", fail)
    monkeypatch.setattr(module, "launch_detached", lambda *_: pytest.fail("launcher called"))
    result = module.compose_message("email", "fixture", "fixture-secret")
    assert "not composed" in result.lower() and "fixture-secret" not in result


@pytest.mark.parametrize("module", [clipboard, tools], ids=["direct", "exported"])
def test_clipboard_exception_does_not_echo_secret(monkeypatch, module):
    monkeypatch.setattr(module, "_broker_owned_system_executor_available", lambda: True)
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/wl-copy")
    def fail(*_args, **_kwargs):
        raise RuntimeError("fixture-secret")
    monkeypatch.setattr(module.subprocess, "run", fail)
    result = module.set_clipboard("fixture-secret")
    assert result.startswith("Error") and "fixture-secret" not in result


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_empty_message_does_not_claim_copy(monkeypatch, approved, module):
    monkeypatch.setattr(module, "set_clipboard", lambda *_: pytest.fail("clipboard called"))
    monkeypatch.setattr(module, "launch_detached", lambda *_: True)
    result = module.compose_message("email", "fixture", "")
    assert "requested" in result.lower() and "clipboard" not in result.lower()
    assert "unverified" in result.lower()


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_other_app_denial_is_not_reported_as_opened(monkeypatch, approved, module):
    monkeypatch.setattr(module, "set_clipboard", lambda _: "Copied text to clipboard.")
    monkeypatch.setattr(module, "open_application", lambda _: "Denied: fixture")
    result = module.compose_message("other", "fixture", "fixture-secret")
    assert "could not" in result.lower() and "clipboard" in result.lower()
    assert "fixture-secret" not in result


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_approval_verification_denial_precedes_any_copy(monkeypatch, module):
    monkeypatch.setattr(approval, "request_bound_approval", lambda *a, **kw: ("fixture", None))
    monkeypatch.setattr(approval, "verify_and_consume", lambda *a, **kw: (False, "Denied: fixture"))
    monkeypatch.setattr(module, "set_clipboard", lambda *_: pytest.fail("clipboard called"))
    monkeypatch.setattr(module, "launch_detached", lambda *_: pytest.fail("launcher called"))
    assert module.compose_message("email", "fixture", "secret").startswith("Denied:")


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_nonzero_real_copy_adapter_stops_composer(monkeypatch, approved, module):
    clipboard_module = clipboard if module is files else tools
    monkeypatch.setattr(clipboard_module, "_broker_owned_system_executor_available", lambda: True)
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/wl-copy")
    monkeypatch.setattr(clipboard_module.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=1))
    monkeypatch.setattr(module, "launch_detached", lambda *_: pytest.fail("launcher called"))
    result = module.compose_message("whatsapp", "fixture", "fixture-secret")
    assert "not composed" in result.lower() and "fixture-secret" not in result


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_launcher_exception_reports_partial_copy_without_secret(monkeypatch, approved, module):
    monkeypatch.setattr(module, "set_clipboard", lambda _: "Copied text to clipboard.")
    def fail(*_):
        raise RuntimeError("fixture-secret")
    monkeypatch.setattr(module, "launch_detached", fail)
    result = module.compose_message("email", "fixture", "fixture-secret")
    assert "could not" in result.lower() and "clipboard" in result.lower()
    assert "fixture-secret" not in result


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_fake_clipboard_success_and_launch_request_are_both_attempted(monkeypatch, approved, module):
    clipboard_module = clipboard if module is files else tools
    monkeypatch.setattr(clipboard_module, "_broker_owned_system_executor_available", lambda: True)
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/wl-copy")
    copies, launches = [], []
    def copy(*args, **kwargs):
        copies.append((args, kwargs))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(clipboard_module.subprocess, "run", copy)
    monkeypatch.setattr(module, "launch_detached", lambda cmd: launches.append(cmd) or True)
    result = module.compose_message("email", "fixture", "fixture-secret")
    assert len(copies) == len(launches) == 1
    assert copies[0][1]["input"] == "fixture-secret"
    assert "requested" in result.lower() and "unverified" in result.lower()
    assert "fixture-secret" not in result


@pytest.mark.parametrize("module", [files, tools], ids=["direct", "exported"])
def test_real_launcher_guard_denial_reports_partial_copy(monkeypatch, approved, module):
    monkeypatch.setattr(module, "set_clipboard", lambda _: "Copied text to clipboard.")
    # Real launcher guard remains unavailable. Prevent accidental process launch.
    monkeypatch.setattr(module.shutil, "which", lambda *_: "/fixture/xdg-open")
    monkeypatch.setattr(module.subprocess if module is tools else process.subprocess,
                        "Popen", lambda *a, **kw: pytest.fail("real launcher invoked"))
    result = module.compose_message("email", "fixture", "fixture-secret")
    assert "could not" in result.lower() and "clipboard" in result.lower()
    assert "fixture-secret" not in result
