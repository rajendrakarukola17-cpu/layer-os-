"""Installer failure tests: fixture source, disposable HOME and stubbed tools.

No host packages, services or databases are used. The fake chmod explicitly
refuses /etc paths, and the fake pip never installs or downloads anything.
"""

from __future__ import annotations

from pathlib import Path
import json
import shutil
import subprocess
import sys

import pytest

INSTALLER = Path(__file__).resolve().parents[1] / "features/celina/install.sh"


@pytest.fixture
def simulated_install(tmp_path: Path):
    root = tmp_path / "repo"
    source = root / "features/celina"
    for directory in ("celina_pkg", "celina_hardware", "config", "models"):
        (source / directory).mkdir(parents=True)
    shutil.copy2(INSTALLER, source / "install.sh")
    shutil.copy2(INSTALLER.parent / "atomic_app_publish.py", source / "atomic_app_publish.py")
    shutil.copy2(INSTALLER.parent / "install_transaction.py", source / "install_transaction.py")
    shutil.copy2(INSTALLER.parent / "runtime_launcher.py", source / "runtime_launcher.py")
    (source / "celina_pkg/__init__.py").write_text("")
    (source / "celina_pkg/__main__.py").write_text("print('fixture celina')\n")
    (source / "celina_pkg/router.py").write_text("print('fixture router')\n")
    (source / "celina_pkg/gear0_5_smolLM.py").write_text("gear0_5_smolLM_available = True\n")
    (source / "models/models.yaml").write_text("fixture: true\n")
    (source / "requirements.lock").write_text("# fixture only\n")
    units = root / "system/systemd"
    units.mkdir(parents=True)
    for unit in ("celina", "celina-eventd", "celina-daemon", "celina-voice"):
        (units / f"{unit}.service").write_text("[Service]\nExecStart=%h/fixture\n")

    home = tmp_path / "home with space"
    home.mkdir()
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "celina").write_text("old wrapper\n")
    unit_dir = home / ".config/systemd/user"
    unit_dir.mkdir(parents=True)
    for unit in ("celina", "celina-eventd", "celina-daemon", "celina-voice"):
        (unit_dir / f"{unit}.service").write_text("old unit\n")
    fake = tmp_path / "fake-bin"
    fake.mkdir()
    scripts = {
        "python3": """#!/bin/sh
if [ "$1" = -m ] && [ "$2" = venv ]; then
  [ "${FAIL_STEP:-}" = venv ] && exit 55
  mkdir -p "$4/bin" || exit 1
  if [ "${TEST_FAKE_WRONG_PREFIX:-}" = 1 ]; then
    ln -s "$REAL_PYTHON" "$4/bin/python" || exit 1
  else
    cat > "$4/bin/python" <<'STUB'
#!/bin/sh
if [ "$1" = -I ] && [ "$2" = -c ]; then exit 0; fi
if [ "$1" = -m ] && [ "$2" = pip ]; then
  shift 2
  exec "$(dirname "$0")/pip" "$@"
fi
exec "$REAL_PYTHON" "$@"
STUB
    /bin/chmod +x "$4/bin/python"
  fi
  printf '#!/bin/sh\\n[ "${FAIL_STEP:-}" = pip ] && exit 56\\nexit 0\\n' > "$4/bin/pip"
  /bin/chmod +x "$4/bin/pip"
  exit 0
fi
exit 99
""",
        "cp": """#!/bin/sh
for arg in "$@"; do
  case "$arg" in
    */celina_pkg) [ "${FAIL_STEP:-}" = celina_pkg ] && exit 57;;
    */celina_hardware) [ "${FAIL_STEP:-}" = celina_hardware ] && exit 58;;
    */config) [ "${FAIL_STEP:-}" = config ] && exit 59;;
    */models/models.yaml) [ "${FAIL_STEP:-}" = model_registry ] && exit 60;;
  esac
done
exec /bin/cp "$@"
""",
        "chmod": """#!/bin/sh
for arg in "$@"; do case "$arg" in /etc/*) exit 0;; esac; done
exec /bin/chmod "$@"
""",
        "systemctl": '#!/bin/sh\necho invoked >> "$STUB_LOG"\nexit 0\n',
    }
    for name, content in scripts.items():
        path = fake / name
        path.write_text(content)
        path.chmod(0o755)
    env = {
        "PATH": f"{fake}:/usr/bin:/bin",
        "HOME": str(home),
        "DRY_RUN": "false",
        "REAL_PYTHON": sys.executable,
        "STUB_LOG": str(tmp_path / "systemctl.log"),
        "PYTHONPATH": "",
    }
    return source, home, env


@pytest.mark.parametrize(
    "failure",
    [
        "venv",
        "pip",
        "celina_pkg",
        "model_registry",
        "celina_hardware",
        "config",
        "import",
        "import_secondary",
    ],
)
def test_required_failure_never_publishes_wrappers_or_units(simulated_install, failure):
    source, home, env = simulated_install
    env["FAIL_STEP"] = failure
    if failure == "import":
        (source / "celina_pkg/router.py").write_text(
            "raise RuntimeError('fixture import failure')\n"
        )
    if failure == "import_secondary":
        (source / "celina_pkg/gear0_5_smolLM.py").write_text(
            "raise RuntimeError('secondary import failure')\n"
        )
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0, result.stdout + result.stderr
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    for unit in ("celina", "celina-eventd", "celina-daemon"):
        assert (home / f".config/systemd/user/{unit}.service").read_text() == "old unit\n"
    assert not Path(env["STUB_LOG"]).exists()
    assert "Creating helper script:" not in result.stdout


def test_successful_fixture_install_preserves_edited_model_registry(simulated_install):
    source, home, env = simulated_install
    registry = home / ".local/share/celina/app/models/models.yaml"
    registry.parent.mkdir(parents=True)
    registry.write_text("operator edited\n")
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert registry.read_text() == "operator edited\n"
    assert (home / ".local/bin/celina").read_text() != "old wrapper\n"
    # Exactly two systemctl invocations on the success path:
    # daemon-reload, then enable celina.service + celina-eventd.service
    # (reboot persistence; celina-daemon deliberately not enabled).
    assert Path(env["STUB_LOG"]).read_text().strip() == "invoked\ninvoked"
    retained = list((home / ".local/share/celina").glob(".app-publication.*"))
    assert len(retained) == 1
    assert (retained[0] / "models/models.yaml").read_text() == "operator edited\n"


@pytest.mark.parametrize("unit", ["celina", "celina-eventd", "celina-daemon"])
def test_missing_unit_stops_before_venv_app_or_wrapper_changes(simulated_install, unit):
    source, home, env = simulated_install
    units = source.parent.parent / "system/systemd"
    (units / f"{unit}.service").unlink()
    venv_marker = home / ".local/share/celina/venv/keep"
    venv_marker.parent.mkdir(parents=True)
    venv_marker.write_text("old venv\n")
    app_marker = home / ".local/share/celina/app/celina_pkg/router.py"
    app_marker.parent.mkdir(parents=True)
    app_marker.write_text("old app\n")
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert f"Missing systemd unit: {unit}.service" in result.stderr
    assert venv_marker.read_text() == "old venv\n"
    assert not (venv_marker.parent / "bin").exists()
    assert app_marker.read_text() == "old app\n"
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    for name in ("celina", "celina-eventd", "celina-daemon"):
        assert (home / f".config/systemd/user/{name}.service").read_text() == "old unit\n"
    assert not Path(env["STUB_LOG"]).exists()


def test_explicit_unit_source_override_is_respected(simulated_install, tmp_path):
    source, home, env = simulated_install
    units = tmp_path / "custom units"
    units.mkdir()
    for name in ("celina", "celina-eventd", "celina-daemon", "celina-voice"):
        (units / f"{name}.service").write_text("[Service]\nExecStart=%h/custom\n")
    env["CELINA_UNIT_SRC"] = str(units)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    # The 3 long-standing units must be rendered from the override source.
    # celina-voice.service is validated by the installer preflight but its
    # publication is not asserted here (not established as unconditional).
    for name in ("celina", "celina-eventd", "celina-daemon"):
        assert "%h/custom" in (home / f".config/systemd/user/{name}.service").read_text()


@pytest.mark.parametrize(
    "failure",
    [
        "partial_package",
        "model_registry",
        "celina_hardware",
        "config",
        "import",
        "import_secondary",
    ],
)
def test_staging_failure_preserves_previous_app_tree(simulated_install, failure):
    source, home, env = simulated_install
    app = home / ".local/share/celina/app"
    (app / "celina_pkg").mkdir(parents=True)
    (app / "celina_pkg/router.py").write_text("old router bytes\n")
    (app / "old marker").write_text("old application\n")
    before = {p.relative_to(app): p.read_bytes() for p in app.rglob("*") if p.is_file()}
    if failure == "partial_package":
        fake_cp = Path(env["PATH"].split(":")[0]) / "cp"
        fake_cp.write_text(
            "#!/bin/sh\n"
            'if [ "$2" = "$SOURCE_PKG" ]; then\n'
            '  /bin/mkdir -p "$3/celina_pkg"\n'
            '  printf "partial copy\\n" > "$3/celina_pkg/router.py"\n'
            "  exit 57\n"
            "fi\n"
            'exec /bin/cp "$@"\n'
        )
        env["SOURCE_PKG"] = str(source / "celina_pkg")
    elif failure == "import":
        (source / "celina_pkg/router.py").write_text("raise RuntimeError('fixture fail')\n")
    elif failure == "import_secondary":
        (source / "celina_pkg/gear0_5_smolLM.py").write_text("raise RuntimeError('fixture fail')\n")
    else:
        env["FAIL_STEP"] = failure
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0, result.stdout + result.stderr
    after = {p.relative_to(app): p.read_bytes() for p in app.rglob("*") if p.is_file()}
    assert after == before
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()
    root = home / ".local/share/celina"
    stages = list(root.glob(".app-publication.*"))
    record = root / ".install-transaction.json"
    if record.exists():
        # A first-install venv failure cannot be auto-recovered; retain evidence.
        assert len(stages) == 1
        assert json.loads(record.read_text())["stage"] == stages[0].name
    else:
        assert not stages


def test_publication_failure_preserves_old_app_and_candidate_without_publishing_wrappers(simulated_install):
    source, home, env = simulated_install
    app = home / ".local/share/celina/app"
    app.mkdir(parents=True)
    (app / "old-marker").write_text("old app")
    (source / "atomic_app_publish.py").write_text("raise RuntimeError('injected publication failure')\n")
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env, cwd=home, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert "Atomic app publication failed or is uncertain" in result.stderr
    assert (app / "old-marker").read_text() == "old app"
    candidates = list(app.parent.glob(".app-publication.*"))
    assert len(candidates) == 1 and (candidates[0] / "celina_pkg/router.py").is_file()
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()


def test_installed_layout_import_failure_stops_before_wrappers(simulated_install):
    source, home, env = simulated_install
    (source / "celina_pkg/router.py").write_text(
        "if '.app-publication.' not in __file__:\n    raise RuntimeError('installed path failure')\n"
    )
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "Installed import verification failed" in result.stderr
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()
    assert not list((home / ".local/share/celina").glob(".app-publication.*"))


def test_failed_staging_of_operator_registry_preserves_existing_registry(simulated_install):
    source, home, env = simulated_install
    registry = home / ".local/share/celina/app/models/models.yaml"
    registry.parent.mkdir(parents=True)
    registry.write_text("operator managed\n")
    env["FAIL_STEP"] = "model_registry"
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "Staging existing model registry failed" in result.stderr
    assert registry.read_text() == "operator managed\n"
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()
    assert not list((home / ".local/share/celina").glob(".app-publication.*"))


def test_unit_render_failure_stops_before_venv_app_or_wrapper_changes(simulated_install, tmp_path):
    source, home, env = simulated_install
    fake_sed = Path(env["PATH"].split(":")[0]) / "sed"
    fake_sed.write_text(
        '#!/bin/sh\ncase "$*" in *celina-eventd.service*) echo "fixture sed failed" >&2; exit 19;; esac\n'
        'exec /bin/sed "$@"\n'
    )
    fake_sed.chmod(0o755)
    temp = tmp_path / "tmp"
    temp.mkdir()
    env["TMPDIR"] = str(temp)
    app = home / ".local/share/celina/app/celina_pkg/router.py"
    app.parent.mkdir(parents=True)
    app.write_text("old app\n")
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "render" in result.stderr.lower()
    assert app.read_text() == "old app\n"
    assert not (home / ".local/share/celina/venv").exists()
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    for name in ("celina", "celina-eventd", "celina-daemon"):
        assert (home / f".config/systemd/user/{name}.service").read_text() == "old unit\n"
    assert not Path(env["STUB_LOG"]).exists()
    assert not list(temp.iterdir())


def test_unit_publication_failure_preserves_failed_unit_and_skips_reload(simulated_install):
    source, home, env = simulated_install
    fake_install = Path(env["PATH"].split(":")[0]) / "install"
    fake_install.write_text(
        '#!/bin/sh\ncase "$*" in *celina-eventd.service*) printf "partial" > "$4"; exit 20;; esac\n'
        'exec /usr/bin/install "$@"\n'
    )
    fake_install.chmod(0o755)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "celina-eventd.service" in result.stderr
    unit_dir = home / ".config/systemd/user"
    assert (unit_dir / "celina-eventd.service").read_text() == "old unit\n"
    assert (unit_dir / "celina-daemon.service").read_text() == "old unit\n"
    assert not list(unit_dir.glob(".*.service.*"))
    assert not Path(env["STUB_LOG"]).exists()


def test_wrapper_chmod_failure_preserves_old_wrapper_and_skips_units(simulated_install):
    source, home, env = simulated_install
    wrapper = home / ".local/bin/celina-island"
    wrapper.write_text("old island wrapper\n")
    fake_chmod = Path(env["PATH"].split(":")[0]) / "chmod"
    fake_chmod.write_text(
        '#!/bin/sh\ncase "$*" in *celina-island*) echo "fixture chmod failure" >&2; exit 21;; '
        '*/etc/*) exit 0;; esac\nexec /bin/chmod "$@"\n'
    )
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "celina-island" in result.stderr
    assert wrapper.read_text() == "old island wrapper\n"
    assert not list(wrapper.parent.glob(".*.wrapper.*"))
    for unit in ("celina", "celina-eventd", "celina-daemon"):
        assert (home / f".config/systemd/user/{unit}.service").read_text() == "old unit\n"
    assert not Path(env["STUB_LOG"]).exists()


def test_celly_publication_failure_preserves_old_link_and_skips_units(simulated_install):
    source, home, env = simulated_install
    celly = home / ".local/bin/celly"
    celly.symlink_to("old-celina")
    fake_mv = Path(env["PATH"].split(":")[0]) / "mv"
    fake_mv.write_text(
        '#!/bin/sh\ncase "$*" in *"/.local/bin/celly") exit 23;; esac\nexec /bin/mv "$@"\n'
    )
    fake_mv.chmod(0o755)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "Failed to publish celly" in result.stderr
    assert celly.is_symlink() and celly.readlink() == Path("old-celina")
    assert not list(celly.parent.glob(".celly.link.*"))
    for unit in ("celina", "celina-eventd", "celina-daemon"):
        assert (home / f".config/systemd/user/{unit}.service").read_text() == "old unit\n"
    assert not Path(env["STUB_LOG"]).exists()


def test_celly_copy_fallback_is_executable_when_symlink_unavailable(simulated_install):
    source, home, env = simulated_install
    fake_ln = Path(env["PATH"].split(":")[0]) / "ln"
    # The simulated venv also uses ln, so fail only the relative celly link.
    fake_ln.write_text(
        '#!/bin/sh\n[ "$1" = -s ] && [ "$2" = celina ] && exit 1\nexec /bin/ln "$@"\n'
    )
    fake_ln.chmod(0o755)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    celly = home / ".local/bin/celly"
    assert celly.is_file() and not celly.is_symlink()
    assert celly.read_bytes() == (home / ".local/bin/celina").read_bytes()
    assert celly.stat().st_mode & 0o111
    assert not list(celly.parent.glob(".celly.link.*"))


def test_competing_installer_fails_before_venv_or_app_changes(simulated_install):
    import fcntl

    source, home, env = simulated_install
    share = home / ".local/share/celina"
    share.mkdir(parents=True)
    lock = share / ".install.lock"
    app_marker = share / "app/keep"
    app_marker.parent.mkdir()
    app_marker.write_text("old app\n")
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(
            ["/bin/bash", str(source / "install.sh")],
            env=env,
            cwd=home,
            capture_output=True,
            text=True,
            timeout=20,
        )
    assert result.returncode != 0
    assert "lock" in (result.stdout + result.stderr).lower()
    assert not (share / "venv").exists()
    assert app_marker.read_text() == "old app\n"
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()


def test_failed_install_releases_lock_for_next_installer(simulated_install):
    import fcntl

    source, home, env = simulated_install
    env["FAIL_STEP"] = "venv"
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    lock = home / ".local/share/celina/.install.lock"
    assert lock.is_file()
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)


@pytest.mark.parametrize("flag", ["--dry-run", "--check-upgrade"])
def test_read_only_modes_do_not_take_or_create_installer_lock(simulated_install, flag):
    source, home, env = simulated_install
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh"), flag],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (home / ".local/share/celina/.install.lock").exists()


def test_two_installer_processes_do_not_run_venv_setup_together(simulated_install, tmp_path):
    import time

    source, home, env = simulated_install
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    fake_python.write_text(
        "#!/bin/sh\n"
        'touch "$STARTED"\n'
        'while [ ! -f "$RELEASE" ]; do /bin/sleep 0.02; done\n'
        "exit 55\n"
    )
    started, release = tmp_path / "started", tmp_path / "release"
    env.update(STARTED=str(started), RELEASE=str(release))
    first = subprocess.Popen(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 8
        while not started.exists() and first.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists(), "first installer did not reach the venv step"
        second = subprocess.run(
            ["/bin/bash", str(source / "install.sh")],
            env=env,
            cwd=home,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert second.returncode != 0
        assert any(word in (second.stdout + second.stderr).lower() for word in ("lock", "interrupted"))
        assert "Creating Python venv" not in second.stdout
    finally:
        release.touch()
        first.wait(timeout=10)


def test_installer_rejects_symlink_lock_file(simulated_install, tmp_path):
    source, home, env = simulated_install
    target = tmp_path / "untouched"
    target.write_text("keep\n")
    lock = home / ".local/share/celina/.install.lock"
    lock.parent.mkdir(parents=True)
    lock.symlink_to(target)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert "lock" in (result.stdout + result.stderr).lower()
    assert target.read_text() == "keep\n"
    assert not (lock.parent / "venv").exists()


def test_installer_fails_before_venv_if_flock_fails(simulated_install):
    source, home, env = simulated_install
    fake_flock = Path(env["PATH"].split(":")[0]) / "flock"
    fake_flock.write_text("#!/bin/sh\nexit 1\n")
    fake_flock.chmod(0o755)
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert "lock" in (result.stdout + result.stderr).lower()
    assert not (home / ".local/share/celina/venv").exists()
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()


@pytest.mark.parametrize("failure", ["celina_pkg", "model_registry", "celina_hardware", "config"])
def test_source_staging_failure_does_not_touch_existing_venv(simulated_install, tmp_path, failure):
    source, home, env = simulated_install
    venv = home / ".local/share/celina/venv"
    venv.mkdir(parents=True)
    (venv / "keep").write_text("existing venv data\n")
    called = tmp_path / "venv-was-invoked"
    fake_python = Path(env["PATH"].split(":")[0]) / "python3"
    original = fake_python.read_text()
    fake_python.write_text(original.replace("#!/bin/sh\n", '#!/bin/sh\ntouch "$VENV_CALLED"\n', 1))
    env.update(FAIL_STEP=failure, VENV_CALLED=str(called))
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert not called.exists(), result.stdout + result.stderr
    assert (venv / "keep").read_text() == "existing venv data\n"
    assert not (venv / "bin").exists()
    assert (home / ".local/bin/celina").read_text() == "old wrapper\n"
    assert not Path(env["STUB_LOG"]).exists()


@pytest.mark.parametrize("failure", ["partial_package", "existing_registry"])
def test_early_staging_failure_keeps_venv_and_existing_app(simulated_install, tmp_path, failure):
    source, home, env = simulated_install
    share = home / ".local/share/celina"
    venv = share / "venv"
    venv.mkdir(parents=True)
    (venv / "keep").write_text("old venv\n")
    app = share / "app"
    (app / "models").mkdir(parents=True)
    (app / "models/models.yaml").write_text("operator registry\n")
    (app / "keep").write_text("old app\n")
    called = tmp_path / "venv-was-invoked"
    fake_bin = Path(env["PATH"].split(":")[0])
    fake_python = fake_bin / "python3"
    fake_python.write_text(
        fake_python.read_text().replace("#!/bin/sh\n", '#!/bin/sh\ntouch "$VENV_CALLED"\n', 1)
    )
    env["VENV_CALLED"] = str(called)
    if failure == "existing_registry":
        env["FAIL_STEP"] = "model_registry"
    else:
        (fake_bin / "cp").write_text(
            "#!/bin/sh\n"
            'if [ "$2" = "$SOURCE_PKG" ]; then\n'
            '  /bin/mkdir -p "$3/celina_pkg"\n'
            '  printf "partial\\n" > "$3/celina_pkg/router.py"\n'
            "  exit 1\n"
            'fi\nexec /bin/cp "$@"\n'
        )
        env["SOURCE_PKG"] = str(source / "celina_pkg")
    result = subprocess.run(
        ["/bin/bash", str(source / "install.sh")],
        env=env,
        cwd=home,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert not called.exists(), result.stdout + result.stderr
    assert (venv / "keep").read_text() == "old venv\n"
    assert (app / "keep").read_text() == "old app\n"
    assert (app / "models/models.yaml").read_text() == "operator registry\n"
    assert not list(share.glob(".app-publication.*"))
