"""State-import fail-closed tests with temporary archives and SQLite data."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from celina_pkg import state_ops


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    cfg = tmp_path / "config"
    source.mkdir()
    cfg.mkdir()
    with sqlite3.connect(source / "memory.db") as conn:
        conn.execute("CREATE TABLE items (value TEXT)")
        conn.execute("INSERT INTO items VALUES ('archive')")
    (cfg / "neural-schema.json").write_text('{"old": true}')
    output = tmp_path / "backup.tar.gz"
    state_ops.export_state(output, base_dir=source, config_dir=cfg)
    return output


def test_dry_run_still_inspects_archive_without_creating_destination(archive, tmp_path):
    base, cfg = tmp_path / "dest", tmp_path / "dest-config"
    plan = state_ops.import_state(archive, dry_run=True, base_dir=base, config_dir=cfg)
    assert plan["verified"] is True
    assert {item["arcname"] for item in plan["planned"]} >= {
        "data/memory.db",
        "config/neural-schema.json",
    }
    assert not base.exists() and not cfg.exists()


@pytest.mark.parametrize("safety_backup", [True, False])
def test_import_apply_refuses_before_modifying_live_database_and_wal(
    archive, tmp_path, safety_backup
):
    base, cfg = tmp_path / "dest", tmp_path / "dest-config"
    base.mkdir()
    cfg.mkdir()
    db = base / "memory.db"
    config_file = cfg / "neural-schema.json"
    config_file.write_text('{"existing": true}')
    with sqlite3.connect(db) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        writer.execute("CREATE TABLE items (value TEXT)")
        writer.execute("INSERT INTO items VALUES ('current live data')")
        writer.commit()
        wal, shm = Path(f"{db}-wal"), Path(f"{db}-shm")
        before_db, before_wal = db.read_bytes(), wal.read_bytes()
        before_cfg = config_file.read_bytes()
        assert shm.exists()
        with pytest.raises(RuntimeError, match="State import is disabled"):
            state_ops.import_state(
                archive,
                base_dir=base,
                config_dir=cfg,
                create_safety_backup=safety_backup,
            )
        assert db.read_bytes() == before_db
        assert wal.read_bytes() == before_wal
        assert shm.exists()
        assert config_file.read_bytes() == before_cfg
        assert not (base / "backups").exists()
        assert writer.execute("SELECT value FROM items").fetchall() == [("current live data",)]
    with sqlite3.connect(db) as check:
        assert check.execute("SELECT value FROM items").fetchall() == [("current live data",)]


def test_import_apply_refuses_even_for_an_empty_profile(archive, tmp_path):
    base, cfg = tmp_path / "dest", tmp_path / "dest-config"
    with pytest.raises(RuntimeError, match="State import is disabled"):
        state_ops.import_state(archive, base_dir=base, config_dir=cfg)
    assert not base.exists() and not cfg.exists()


def test_cli_reports_disabled_import_but_allows_dry_run(archive, tmp_path, capsys):
    profile = tmp_path / "profile"
    assert state_ops.run_cli(["import", str(archive), "--profile", str(profile)]) == 1
    output = capsys.readouterr()
    assert "State import is disabled" in output.err
    assert not profile.exists()
    assert state_ops.run_cli(["import", str(archive), "--profile", str(profile), "--dry-run"]) == 0
    output = capsys.readouterr()
    assert "DRY-RUN" in output.out
    assert not profile.exists()


def test_router_entrypoint_refuses_apply(archive, tmp_path):
    profile = tmp_path / "profile"
    result = subprocess.run(
        [
            sys.executable,
            "-P",
            "-m",
            "celina_pkg",
            "import",
            str(archive),
            "--profile",
            str(profile),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "State import is disabled" in result.stderr
    assert not profile.exists()
