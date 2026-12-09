"""Real installer early-failure recovery; disposable homes and stubbed pip."""
from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


def seed_legacy(home: Path):
    root = home / ".local/share/celina"
    venv = root / "venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "keep").write_text("original dependency data\n")
    (venv / "bin/legacy").write_text("old executable\n")
    (venv / "link").symlink_to("keep")
    app = root / "app"
    app.mkdir()
    (app / "keep").write_text("old app\n")
    return root, venv, app


def install(source, home, env, *args):
    return subprocess.run(["/bin/bash", str(source / "install.sh"), *args],
                          env=env, cwd=home, capture_output=True, text=True, timeout=30)


def inject_venv_mutation(env):
    python = Path(env["PATH"].split(":")[0]) / "python3"
    script = python.read_text()
    script = script.replace('  [ "${FAIL_STEP:-}" = venv ] && exit 55',
                            '  echo mutated > "$4/keep"\n  [ "${FAIL_STEP:-}" = venv ] && exit 55')
    python.write_text(script)


@pytest.mark.parametrize("failure", ["venv", "pip", "import", "secondary"])
@pytest.mark.parametrize("fail_fast", [False, True])
def test_early_failure_restores_old_venv_and_retains_mutated_tree(simulated_install, failure, fail_fast):
    source, home, env = simulated_install
    root, venv, app = seed_legacy(home)
    inject_venv_mutation(env)
    if failure in ("venv", "pip"):
        env["FAIL_STEP"] = failure
    elif failure == "import":
        (source / "celina_pkg/router.py").write_text("raise RuntimeError('fixture import failure')\n")
    else:
        (source / "celina_pkg/gear0_5_smolLM.py").write_text("raise RuntimeError('fixture secondary failure')\n")
    result = install(source, home, env, *(["--fail-fast"] if fail_fast else []))
    assert result.returncode != 0
    assert (venv / "keep").read_text() == "original dependency data\n"
    assert (venv / "bin/legacy").read_text() == "old executable\n"
    assert (venv / "link").is_symlink() and (venv / "link").read_text() == "original dependency data\n"
    assert (app / "keep").read_text() == "old app\n"
    retained = list(root.glob(".venv-backup.*/venv"))
    assert len(retained) == 1
    assert (retained[0] / "keep").read_text() == "mutated\n"
    assert "retained" in result.stderr.lower()


def test_snapshot_copy_failure_never_invokes_venv_or_changes_existing(simulated_install, tmp_path):
    source, home, env = simulated_install
    root, venv, app = seed_legacy(home)
    fake = Path(env["PATH"].split(":")[0]) / "cp"
    fake.write_text('''#!/bin/sh
if [ "$1" = -a ] && [ "$2" = -- ]; then exit 71; fi
exec /bin/cp "$@"
''')
    fake.chmod(0o755)
    called = tmp_path / "called"
    python = Path(env["PATH"].split(":")[0]) / "python3"
    python.write_text(python.read_text().replace("#!/bin/sh\n", '#!/bin/sh\ntouch "$CALLED"\n', 1))
    env["CALLED"] = str(called)
    result = install(source, home, env)
    assert result.returncode != 0
    assert "backup" in result.stderr.lower() or "snapshot" in result.stderr.lower()
    assert not called.exists()
    assert (venv / "keep").read_text() == "original dependency data\n"
    assert (app / "keep").read_text() == "old app\n"
    assert len(list(root.glob(".venv-backup.*"))) == 1


def test_success_retains_original_venv_backup(simulated_install):
    source, home, env = simulated_install
    root, venv, _ = seed_legacy(home)
    inject_venv_mutation(env)
    result = install(source, home, env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (venv / "keep").read_text() == "mutated\n"
    retained = list(root.glob(".venv-backup.*/venv"))
    assert len(retained) == 1
    assert (retained[0] / "keep").read_text() == "original dependency data\n"


def test_no_automatic_venv_restore_after_app_exchange_uncertainty(simulated_install):
    source, home, env = simulated_install
    root, venv, app = seed_legacy(home)
    inject_venv_mutation(env)
    publisher = source / "atomic_app_publish.py"
    original = publisher.read_text()
    needle = "        _renameat2(fd, stage.name, app.name, flags)\n"
    assert original.count(needle) == 1
    publisher.write_text(original.replace(needle, needle + "        raise RuntimeError('injected after exchange')\n"))
    result = install(source, home, env)
    assert result.returncode != 0
    assert "uncertain" in result.stderr.lower()
    assert (venv / "keep").read_text() == "mutated\n"
    backup = list(root.glob(".venv-backup.*/venv"))
    assert len(backup) == 1 and (backup[0] / "keep").read_text() == "original dependency data\n"
    retained_apps = list(root.glob(".app-publication.*"))
    assert len(retained_apps) == 1 and (retained_apps[0] / "keep").read_text() == "old app\n"
    assert (app / "celina_pkg/router.py").exists()
