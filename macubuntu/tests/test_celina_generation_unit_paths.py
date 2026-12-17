"""Service launch templates must use generation-pinning installed wrappers."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
UNITS = ROOT / "system/systemd"


@pytest.mark.parametrize(
    ("unit", "start"),
    [
        ("celina.service", "%h/.local/bin/celina-dbus --daemon"),
        ("celina-daemon.service", "%h/.local/bin/celina-dbus --daemon"),
        ("celina-eventd.service", "%h/.local/bin/celina-eventd --daemon"),
        ("celina-voice.service", "%h/.local/bin/celina-voice --serve"),
        ("celina-memory.service", "%h/.local/bin/celina-kg-promoter --daemon"),
        ("celina-self-improve.service", "%h/.local/bin/celina-self-improve"),
        ("celina-web-watch@.service", "/home/%i/.local/bin/celina-web-watch --run-once"),
        ("celina-npu@.service", "/home/%i/.local/bin/celina-npu-runner --whisper-model-dir"),
    ],
)
def test_service_source_targets_installed_launcher_wrapper(unit, start):
    text = (UNITS / unit).read_text()
    assert f"ExecStart={start}" in text
    assert "NoNewPrivileges=" in text
    assert "RestrictSUIDSGID=" in text


@pytest.mark.parametrize(
    ("wrapper", "module"),
    [
        ("celina-kg-promoter", "celina_pkg.kg_promoter"),
        ("celina-self-improve", "celina_pkg.learning.self_improve"),
        ("celina-web-watch", "celina_pkg.tools.web_watch"),
        ("celina-npu-runner", "celina_pkg.neural.npu_worker"),
    ],
)
def test_real_installer_wrapper_executes_matching_app_module(simulated_install, wrapper, module):
    source, home, env = simulated_install
    path = source / Path(*module.split("."))
    path.parent.mkdir(parents=True, exist_ok=True)
    for parent in (path.parent, path.parent.parent):
        if parent != source and parent.is_relative_to(source / "celina_pkg"):
            (parent / "__init__.py").touch()
    path.with_suffix(".py").write_text(
        "import json,os,sys\n"
        f"print(json.dumps({{'module': {module!r},'args':sys.argv[1:], 'path':os.environ['PYTHONPATH']}}))\n"
    )
    install = subprocess.run(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                             capture_output=True, text=True, timeout=30)
    assert install.returncode == 0, install.stdout + install.stderr
    result = subprocess.run([str(home / ".local/bin" / wrapper), "--fixture", "two words"],
                            env=env, cwd=home, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    import json
    data = json.loads(result.stdout)
    assert data["module"] == module and data["args"] == ["--fixture", "two words"]
    assert data["path"] == str(home / ".local/share/celina/app")


def test_default_off_broker_unit_remains_separate_and_not_enabled_by_installer():
    unit = (UNITS / "celina-approval-broker.service").read_text()
    assert "DEFAULT-OFF" in unit
    assert "--expected-uid SUBSTITUTE_SESSION_UID" in unit
    installer = (ROOT / "features/celina/install.sh").read_text()
    assert not re.search(r"^make_wrapper celina-approval-broker", installer, re.M)


def test_wrapped_units_do_not_force_legacy_pythonpath():
    for name in ("celina.service", "celina-daemon.service", "celina-eventd.service",
                 "celina-voice.service", "celina-web-watch@.service", "celina-npu@.service"):
        assert "Environment=PYTHONPATH=" not in (UNITS / name).read_text()


def test_installer_wrapper_modules_match_both_launcher_allowlists():
    import ast
    installer = (ROOT / "features/celina/install.sh").read_text()
    modules = set(re.findall(r"^make_wrapper\s+[a-z0-9-]+\s+(celina_pkg[\w.]*)", installer, re.M))
    assert modules
    for file in (ROOT / "features/celina/runtime_launcher.py",
                 ROOT / "features/celina/celina_pkg/release_launch.py"):
        tree = ast.parse(file.read_text())
        assignments = [n for n in tree.body if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id in {"_MODULES", "_WRAPPER_MODULES"} for t in n.targets)]
        assert len(assignments) == 1
        value = assignments[0].value
        assert isinstance(value, ast.Call) and len(value.args) == 1
        assert modules <= set(ast.literal_eval(value.args[0]))


def test_real_installer_publishes_current_core_unit_templates(simulated_install):
    import shutil

    source, home, env = simulated_install
    units = source.parent.parent / "system/systemd"
    expected = {
        "celina": "%h/.local/bin/celina-dbus --daemon",
        "celina-daemon": "%h/.local/bin/celina-dbus --daemon",
        "celina-eventd": "%h/.local/bin/celina-eventd --daemon",
        "celina-voice": "%h/.local/bin/celina-voice --serve",
    }
    for name in expected:
        shutil.copy2(UNITS / f"{name}.service", units / f"{name}.service")
    result = subprocess.run(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    for name, command in expected.items():
        rendered = (home / f".config/systemd/user/{name}.service").read_text()
        assert f"ExecStart={command}" in rendered
        assert "Environment=PYTHONPATH=" not in rendered
        assert "NoNewPrivileges=" in rendered
