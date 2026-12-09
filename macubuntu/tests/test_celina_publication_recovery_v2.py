"""Journal app identity and advisory inspection in disposable homes."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import subprocess

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401
from test_celina_install_journal import initial_install, interrupt_before_publication
from test_celina_venv_early_recovery import inject_venv_mutation, install


def fail_around_app_exchange(fixture, point):
    source, home, env, root = initial_install(fixture)
    (root / "venv/keep").write_text("old venv\n")
    (root / "app/operator-marker").write_text("old app\n")
    inject_venv_mutation(env)
    publisher = source / "atomic_app_publish.py"
    original = publisher.read_text()
    needle = "        _renameat2(fd, stage.name, app.name, flags)\n"
    assert original.count(needle) == 1
    replacement = ("        raise RuntimeError('before exchange')\n" + needle
                   if point == "before" else needle + "        raise RuntimeError('after exchange')\n")
    publisher.write_text(original.replace(needle, replacement))
    result = install(source, home, env)
    assert result.returncode != 0
    return source, home, env, root


def inspect(source, home, env):
    return install(source, home, env, "--inspect-interrupted-upgrade")


def tree_metadata(home):
    paths = [home, *home.rglob("*")]
    return {str(p.relative_to(home)): (p.lstat().st_ino, p.lstat().st_mode, p.lstat().st_mtime_ns,
                                      os.readlink(p) if p.is_symlink() else None)
            for p in paths}


def test_before_exchange_inspection_and_recovery_refusal(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    marker = root / ".install-transaction.json"
    record = json.loads(marker.read_text())
    assert record["format"] == "celina.legacy-install.v2"
    stage = root / record["stage"]
    assert stage.is_dir() and (stage / "celina_pkg/router.py").is_file()
    before = tree_metadata(home)
    result = inspect(source, home, env)
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["phase"] == "publishing"
    assert report["app_publication"] == "not-exchanged"
    assert report["stage"] == stage.name
    assert report["boot_matches"] is True
    assert tree_metadata(home) == before
    recovered = install(source, home, env, "--recover-early-upgrade")
    assert recovered.returncode != 0 and "publication" in recovered.stderr.lower()
    assert marker.exists()
    assert (root / "app/operator-marker").read_text() == "old app\n"
    assert (root / "venv/keep").read_text() == "mutated\n"
    assert (stage / "celina_pkg/router.py").is_file()
    backup = list(root.glob(".venv-backup.*/venv/keep"))
    assert len(backup) == 1 and backup[0].read_text() == "old venv\n"


def test_after_exchange_is_reported_and_cannot_be_early_recovered(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "after")
    before = tree_metadata(home)
    result = inspect(source, home, env)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["app_publication"] == "exchanged"
    stage = root / report["stage"]
    assert (stage / "operator-marker").read_text() == "old app\n"
    assert tree_metadata(home) == before
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode != 0 and "publication" in recovery.stderr.lower()
    assert (root / ".install-transaction.json").is_file()
    assert (root / "venv/keep").read_text() == "mutated\n"
    assert (stage / "operator-marker").read_text() == "old app\n"


def test_changed_staged_app_is_ambiguous_and_not_recovered(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    record = json.loads((root / ".install-transaction.json").read_text())
    stage = root / record["stage"]
    stage.rename(root / "operator-preserved-stage")
    stage.mkdir()
    (stage / "keep").write_text("replacement")
    result = inspect(source, home, env)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["app_publication"] == "ambiguous"
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode != 0
    assert (stage / "keep").read_text() == "replacement"
    assert (root / "operator-preserved-stage/celina_pkg/router.py").exists()
    assert (root / ".install-transaction.json").exists()


def test_v1_early_journal_remains_recoverable(simulated_install, tmp_path):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    journal = root / ".install-transaction.json"
    record = json.loads(journal.read_text())
    assert record["format"] == "celina.legacy-install.v2"
    record["format"] = "celina.legacy-install.v1"
    del record["stage"]
    del record["stage_identity"]
    journal.write_text(json.dumps(record))
    result = inspect(source, home, env)
    assert result.returncode == 0 and json.loads(result.stdout)["phase"] == "venv"
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode == 0, recovery.stderr
    assert (root / "venv/keep").read_text() == "original\n"


def test_v1_publishing_journal_is_manual_review_only(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    journal = root / ".install-transaction.json"
    record = json.loads(journal.read_text())
    record["format"] = "celina.legacy-install.v1"
    del record["stage"]
    del record["stage_identity"]
    journal.write_text(json.dumps(record))
    result = inspect(source, home, env)
    assert result.returncode == 0
    assert json.loads(result.stdout)["app_publication"] == "unknown-v1"
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode != 0 and "publication" in recovery.stderr.lower()
    assert journal.is_file() and (root / "venv/keep").read_text() == "mutated\n"


def test_inspection_uses_shared_existing_lock_and_writes_nothing(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    before = tree_metadata(home)
    with (root / ".install.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = inspect(source, home, env)
    assert result.returncode != 0 and "lock" in result.stderr.lower()
    assert tree_metadata(home) == before


def test_inspection_with_no_record_does_not_create_lock_or_other_files(simulated_install):
    source, home, env = simulated_install
    before = tree_metadata(home)
    result = inspect(source, home, env)
    assert result.returncode != 0
    assert tree_metadata(home) == before
    assert not (home / ".local/share/celina/.install.lock").exists()


def test_inspection_rejects_symlink_record_without_following_it(simulated_install, tmp_path):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    journal = root / ".install-transaction.json"
    journal.rename(root / "saved-journal")
    outside = tmp_path / "outside"
    outside.write_text("operator value")
    journal.symlink_to(outside)
    result = inspect(source, home, env)
    assert result.returncode != 0
    assert journal.is_symlink() and outside.read_text() == "operator value"
    assert (root / "saved-journal").is_file()


@pytest.mark.parametrize("content", ["{}", '{"phase":"venv","phase":"publishing"}', "x" * 5000])
def test_inspection_rejects_corrupt_records_without_disclosing_content(simulated_install, content):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    journal = root / ".install-transaction.json"
    journal.write_text(content)
    before = tree_metadata(home)
    result = inspect(source, home, env)
    assert result.returncode != 0 and not result.stdout
    assert content not in result.stderr
    assert tree_metadata(home) == before


@pytest.mark.parametrize("kind", ["missing", "symlink", "directory"])
def test_inspection_rejects_unsafe_or_missing_lock_without_creation(simulated_install, kind, tmp_path):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    lock = root / ".install.lock"
    lock.rename(root / "saved-lock")
    if kind == "symlink":
        lock.symlink_to(tmp_path / "outside")
    elif kind == "directory":
        lock.mkdir()
    before = tree_metadata(home)
    result = inspect(source, home, env)
    assert result.returncode != 0
    assert tree_metadata(home) == before
    assert not (tmp_path / "outside").exists()


def test_first_install_publication_observation_is_not_recovery(simulated_install):
    source, home, env = simulated_install
    publisher = source / "atomic_app_publish.py"
    text = publisher.read_text()
    needle = "        _renameat2(fd, stage.name, app.name, flags)\n"
    publisher.write_text(text.replace(needle, needle + "        raise RuntimeError('after exchange')\n"))
    assert install(source, home, env).returncode != 0
    root = home / ".local/share/celina"
    result = inspect(source, home, env)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["app_publication"] == "exchanged"
    assert not (root / report["stage"]).exists()
    assert install(source, home, env, "--recover-early-upgrade").returncode != 0
    assert (root / ".install-transaction.json").is_file()


def test_missing_stage_is_ambiguous_not_exchanged(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    journal = json.loads((root / ".install-transaction.json").read_text())
    (root / journal["stage"]).rename(root / "operator-kept-stage")
    result = inspect(source, home, env)
    assert result.returncode == 0
    assert json.loads(result.stdout)["app_publication"] == "ambiguous"
    assert install(source, home, env, "--recover-early-upgrade").returncode != 0


def test_inspection_reports_different_boot_without_changing_files(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    journal = root / ".install-transaction.json"
    record = json.loads(journal.read_text())
    record["boot"] = "00000000-0000-0000-0000-000000000000"
    journal.write_text(json.dumps(record))
    before = tree_metadata(home)
    result = inspect(source, home, env)
    assert result.returncode == 0 and json.loads(result.stdout)["boot_matches"] is False
    assert tree_metadata(home) == before
    assert install(source, home, env, "--recover-early-upgrade").returncode != 0


def test_unsuccessful_early_recovery_retains_recorded_stage(simulated_install):
    source, home, env, root = initial_install(simulated_install)
    (root / "venv/keep").write_text("old")
    env["FAIL_STEP"] = "pip"
    helper = source / "atomic_app_publish.py"
    text = helper.read_text()
    needle = "def restore_venv(snapshot: Path, venv: Path) -> None:\n"
    helper.write_text(text.replace(needle, needle + '    raise OSError("injected recovery failure")\n'))
    assert install(source, home, env).returncode != 0
    record = json.loads((root / ".install-transaction.json").read_text())
    assert record["phase"] == "venv"
    assert (root / record["stage"] / "celina_pkg/router.py").is_file()


def test_inspection_allows_a_cooperating_shared_holder(simulated_install):
    source, home, env, root = fail_around_app_exchange(simulated_install, "before")
    before = tree_metadata(home)
    with (root / ".install.lock").open("r") as held:
        fcntl.flock(held, fcntl.LOCK_SH | fcntl.LOCK_NB)
        result = inspect(source, home, env)
    assert result.returncode == 0, result.stderr
    assert tree_metadata(home) == before


def test_changed_stage_prevents_record_transition_to_publication(simulated_install, tmp_path):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    journal = root / ".install-transaction.json"
    record = json.loads(journal.read_text())
    stage = root / record["stage"]
    stage.rename(root / "kept-original-stage")
    stage.mkdir()
    with (root / ".install.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(["/usr/bin/python3", "-I", str(source / "install_transaction.py"),
                                 "publishing", str(root), str(held.fileno())],
                                env=env, pass_fds=(held.fileno(),), capture_output=True, text=True, timeout=10)
    assert result.returncode != 0 and "staged app identity" in result.stderr.lower()
    assert json.loads(journal.read_text()) == record
    assert (root / "kept-original-stage/celina_pkg/router.py").is_file()
    assert stage.is_dir()
