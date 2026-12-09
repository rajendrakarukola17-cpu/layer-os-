"""Disable uncoordinated cutover, preserving read-only planning and old receipts."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from celina_pkg import db_cutover, db_migration

ROOT = Path(__file__).resolve().parents[1]


def make_db(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE values_table (value TEXT)")
        db.execute("INSERT INTO values_table VALUES (?)", (value,))


def snapshot(root):
    result = {}
    for p in [root, *root.rglob("*")]:
        info = p.lstat()
        result[str(p.relative_to(root))] = (info.st_mode, info.st_ino, info.st_mtime_ns,
                                            os.readlink(p) if p.is_symlink() else
                                            p.read_bytes() if p.is_file() else None)
    return result


def cli(home, *args):
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin",
           "PYTHONPATH": str(ROOT / "features/celina"), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-m", "celina_pkg.db_cutover", *args],
                          cwd=home, env=env, capture_output=True, text=True, timeout=15)


@pytest.mark.parametrize("confirmed", [True, False, None, 1, "yes"])
def test_public_cutover_api_is_disabled_without_any_path_access(tmp_path, monkeypatch, confirmed):
    src, dest = tmp_path / "old/secret.db", tmp_path / "new/secret.db"
    make_db(src, "user data")
    before = snapshot(tmp_path)
    def forbidden(*args, **kwargs):
        raise AssertionError("disabled API must not inspect or copy paths")
    monkeypatch.setattr(db_migration, "copy_sqlite_database", forbidden)
    monkeypatch.setattr(db_migration, "_receipt_matches", forbidden)
    monkeypatch.setattr(db_migration, "_source_state", forbidden)
    with pytest.raises(PermissionError, match="disabled"):
        db_migration.complete_cutover(src, dest, writers_stopped=confirmed)
    assert snapshot(tmp_path) == before and not dest.parent.exists()


@pytest.mark.parametrize("flags", [("--apply", "--writers-stopped"), ("--apply",)])
def test_cli_apply_is_disabled_before_inspecting_any_paths(tmp_path, monkeypatch, capsys, flags):
    def forbidden(*args, **kwargs):
        raise AssertionError("disabled apply must not plan or inspect paths")
    monkeypatch.setattr(db_cutover, "plan", forbidden)
    args = ["--source-dir", str(tmp_path / "nonexistent-secret"),
            "--destination-dir", str(tmp_path / "new"), *flags]
    before = snapshot(tmp_path)
    status = db_cutover.main(args)
    assert status != 0 and "disabled" in capsys.readouterr().err.lower()
    assert snapshot(tmp_path) == before


def test_real_cli_refuses_apply_with_existing_database_and_writer_assertion(tmp_path):
    src, dest = tmp_path / "old", tmp_path / "new"
    make_db(src / "memory.db", "keep")
    before = snapshot(tmp_path)
    result = cli(tmp_path, "--source-dir", str(src), "--destination-dir", str(dest),
                 "--apply", "--writers-stopped")
    assert result.returncode != 0 and "disabled" in result.stderr.lower()
    assert not result.stdout
    assert snapshot(tmp_path) == before


def test_real_cli_plan_still_lists_candidates_without_creating_destination(tmp_path):
    src, dest = tmp_path / "old", tmp_path / "new"
    make_db(src / "memory.db", "private contents")
    before = snapshot(tmp_path)
    result = cli(tmp_path, "--source-dir", str(src), "--destination-dir", str(dest))
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["mode"] == "plan" and data["entries"][0]["status"] == "ready"
    assert "private contents" not in result.stdout
    assert snapshot(tmp_path) == before and not dest.exists()
