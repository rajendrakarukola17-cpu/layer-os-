"""Actual installer must not redirect its pip writes through inherited settings."""
from pathlib import Path
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


@pytest.mark.parametrize("optional", [False, True])
def test_installer_clears_pip_redirects_and_python_overrides(simulated_install, tmp_path, optional):
    source, home, env = simulated_install
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    script = fake_python.read_text()
    needle = '  /bin/chmod +x "$4/bin/pip"\n'
    assert needle in script
    injected = '''  cat > "$4/bin/pip" <<'STUB'
#!/bin/sh
echo PIP_RUN >> "$TEST_PIP_ENV_LOG"
echo "ARGS $*" >> "$TEST_PIP_ENV_LOG"
/usr/bin/env >> "$TEST_PIP_ENV_LOG"
if [ -n "${PIP_TARGET:-}" ]; then
  /bin/mkdir -p "$PIP_TARGET"
  echo redirected > "$PIP_TARGET/written"
fi
exit 0
STUB
  /bin/chmod +x "$4/bin/pip"
'''
    fake_python.write_text(script.replace(needle, injected))
    target = tmp_path / "wrong-target"
    log = tmp_path / "pip-environment"
    if optional:
        (source / "requirements-optional.lock").write_text("# fixture\n")
        env["ENABLE_OPTIONAL_DEPS"] = "true"
    env.update(
        TEST_PIP_ENV_LOG=str(log), PIP_TARGET=str(target), PIP_PREFIX=str(tmp_path / "prefix"),
        PIP_CONFIG_FILE=str(tmp_path / "external-pip-config"), PIP_INDEX_URL="https://example.invalid",
        PYTHONUSERBASE=str(tmp_path / "outside-userbase"), VIRTUAL_ENV=str(tmp_path / "other-venv"),
        PYTHONHOME=str(tmp_path / "invalid-python-home"),
    )
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    log_lines = log.read_text().splitlines()
    assert log_lines.count("PIP_RUN") == (2 if optional else 1)
    commands = [line for line in log_lines if line.startswith("ARGS ")]
    assert all("--require-hashes" in line for line in commands)
    observed = dict(line.split("=", 1) for line in log_lines if "=" in line)
    assert "PIP_TARGET" not in observed
    assert "PIP_PREFIX" not in observed
    assert "PIP_INDEX_URL" not in observed
    assert observed["PIP_CONFIG_FILE"] == "/dev/null"
    assert "PYTHONUSERBASE" not in observed
    assert "PYTHONHOME" not in observed
    assert "VIRTUAL_ENV" not in observed
    assert not target.exists()


def test_installer_refuses_wrong_venv_prefix_before_pip(simulated_install, tmp_path):
    source, home, env = simulated_install
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    script = fake_python.read_text()
    needle = '  /bin/chmod +x "$4/bin/pip"\n'
    assert needle in script
    script = script.replace(
        needle,
        '''  cat > "$4/bin/pip" <<'STUB'
#!/bin/sh
echo pip > "$TEST_PIP_CALLED"
exit 0
STUB
  /bin/chmod +x "$4/bin/pip"
''',
    )
    fake_python.write_text(script)
    called = tmp_path / "pip-called"
    env["TEST_PIP_CALLED"] = str(called)
    env["TEST_FAKE_WRONG_PREFIX"] = "1"
    # The fixture venv's interpreter points directly at the system interpreter,
    # so sys.prefix is outside the expected venv. No real pip is invoked.
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert not called.exists()
    assert not (home / ".local/share/celina/app").exists()


def test_installer_uses_real_venv_and_real_pip_with_empty_fixture_lock(simulated_install):
    source, home, env = simulated_install
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    fake_python.write_text('#!/bin/sh\nexec "$REAL_PYTHON" "$@"\n')
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    venv = home / ".local/share/celina/venv"
    assert (venv / "pyvenv.cfg").is_file()
    result = subprocess.run(
        [str(venv / "bin/python"), "-I", "-c", "import os,sys; print(os.path.samefile(sys.prefix,sys.argv[1]))", str(venv)],
        env=env, capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0 and result.stdout.strip() == "True", result.stderr
    assert (home / ".local/share/celina/app/celina_pkg/router.py").is_file()


def test_installer_refuses_symlinked_existing_venv_before_running_python(simulated_install, tmp_path):
    source, home, env = simulated_install
    share = home / ".local/share/celina"
    share.mkdir(parents=True)
    external = tmp_path / "external-venv"
    external.mkdir()
    (external / "keep").write_text("important")
    (share / "venv").symlink_to(external, target_is_directory=True)
    called = tmp_path / "venv-called"
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    original = fake_python.read_text()
    fake_python.write_text(original.replace("#!/bin/sh\n", '#!/bin/sh\ntouch "$TEST_VENV_CALLED"\n', 1))
    env["TEST_VENV_CALLED"] = str(called)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert not called.exists()
    assert (external / "keep").read_text() == "important"
    assert not (external / "bin").exists()
    assert (share / "venv").is_symlink()
