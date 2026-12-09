"""State export safety tests with disposable databases and archives."""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import subprocess
import sys


def test_busy_database_export_times_out_and_preserves_existing_archive(tmp_path: Path):
    source = tmp_path / "data"
    config = tmp_path / "config"
    source.mkdir()
    config.mkdir()
    db = source / "memory.db"
    archive = tmp_path / "existing.tar.gz"
    sidecar = tmp_path / "existing.tar.gz.sha256"
    archive.write_bytes(b"old archive")
    sidecar.write_bytes(b"old digest")
    script = """
import os
from pathlib import Path
from celina_pkg import state_ops
root=Path(os.environ['TEST_ROOT'])
state_ops._EXPORT_BACKUP_TIMEOUT_SEC=0.2
try:
    state_ops.export_state(root/'existing.tar.gz', base_dir=root/'data', config_dir=root/'config')
except TimeoutError:
    print('bounded timeout')
else:
    raise SystemExit('busy export unexpectedly succeeded')
"""
    env = dict(os.environ, TEST_ROOT=str(tmp_path), HOME=str(tmp_path / "home"))
    with sqlite3.connect(db) as writer:
        assert writer.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        writer.execute("CREATE TABLE records (value TEXT)")
        writer.execute("INSERT INTO records VALUES ('committed')")
        writer.commit()
        writer.execute("BEGIN EXCLUSIVE")
        writer.execute("INSERT INTO records VALUES ('uncommitted')")
        result = subprocess.run(
            [sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=4
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "bounded timeout" in result.stdout
        assert archive.read_bytes() == b"old archive"
        assert sidecar.read_bytes() == b"old digest"
        assert not list(tmp_path.glob(".existing.tar.gz.*.tmp"))
        writer.rollback()
    with sqlite3.connect(db) as check:
        assert check.execute("SELECT value FROM records").fetchall() == [("committed",)]


def test_missing_database_is_an_error_not_a_silent_empty_export(tmp_path):
    import pytest
    from celina_pkg import state_ops

    missing = tmp_path / "missing.db"
    with pytest.raises(FileNotFoundError):
        state_ops._safe_sqlite_online_backup(missing, tmp_path / "staged.db")
    assert not missing.exists()
    assert not (tmp_path / "staged.db").exists()


def test_disappearing_source_aborts_before_replacing_archive(tmp_path, monkeypatch):
    import pytest
    from celina_pkg import state_ops

    data = tmp_path / "data"
    data.mkdir()
    source = data / "memory.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE records (value TEXT)")
    out = tmp_path / "backup.tar.gz"
    out.write_bytes(b"old archive")
    sidecar = tmp_path / "backup.tar.gz.sha256"
    sidecar.write_bytes(b"old digest")
    original = state_ops._safe_sqlite_online_backup

    def disappears(src, dst):
        src.unlink()  # Simulate a source disappearing after enumeration.
        return original(src, dst)

    monkeypatch.setattr(state_ops, "_safe_sqlite_online_backup", disappears)
    with pytest.raises(FileNotFoundError):
        state_ops.export_state(out, base_dir=data, config_dir=tmp_path / "cfg")
    assert out.read_bytes() == b"old archive"
    assert sidecar.read_bytes() == b"old digest"
    assert not source.exists()


def test_export_never_overwrites_selected_source_or_its_wal(tmp_path):
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    source = data / "memory.db"
    with sqlite3.connect(source) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        writer.execute("CREATE TABLE items (v TEXT)")
        writer.execute("INSERT INTO items VALUES ('preserve')")
        writer.commit()
        wal = Path(str(source) + "-wal")
        config = cfg / "neural-schema.json"
        config.write_text('{"protected": true}')
        before_db, before_wal, before_cfg = (
            source.read_bytes(),
            wal.read_bytes(),
            config.read_bytes(),
        )
        for output in (source, wal, config):
            with pytest.raises(ValueError, match="export output conflicts with source"):
                state_ops.export_state(output, base_dir=data, config_dir=cfg)
            assert source.read_bytes() == before_db
            assert wal.read_bytes() == before_wal
            assert config.read_bytes() == before_cfg
        assert writer.execute("SELECT v FROM items").fetchall() == [("preserve",)]


def test_sidecar_hardlink_does_not_modify_linked_file(tmp_path):
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    protected = tmp_path / "unrelated"
    protected.write_text("original")
    archive = tmp_path / "archive.tar.gz"
    sidecar = tmp_path / "archive.tar.gz.sha256"
    os.link(protected, sidecar)
    result = state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    assert protected.read_text() == "original"
    assert sidecar.read_text().startswith(result["archive_sha256"])
    assert sidecar.stat().st_mode & 0o777 == 0o600


def test_export_allows_backups_directory_but_rejects_symlink_to_source(tmp_path):
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    source = data / "memory.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE t (value TEXT)")
    link = tmp_path / "db-alias"
    link.symlink_to(source)
    original = source.read_bytes()
    with pytest.raises(ValueError, match="export output conflicts with source"):
        state_ops.export_state(link, base_dir=data, config_dir=cfg)
    assert source.read_bytes() == original
    result = state_ops.export_state(data / "backups/archive.tar.gz", base_dir=data, config_dir=cfg)
    assert Path(result["archive_path"]).is_file()


def test_backups_symlink_cannot_make_source_database_an_allowed_output(tmp_path):
    import pytest
    from celina_pkg import state_ops

    data = tmp_path / "data"
    data.mkdir()
    source = data / "memory.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE records(v TEXT)")
    (data / "backups").symlink_to(data, target_is_directory=True)
    before = source.read_bytes()
    with pytest.raises(ValueError, match="export output conflicts with source"):
        state_ops.export_state(
            data / "backups/memory.db", base_dir=data, config_dir=tmp_path / "cfg"
        )
    assert source.read_bytes() == before


def test_sidecar_publication_failure_raises_and_cleans_temporary_file(tmp_path, monkeypatch):
    import pytest
    from celina_pkg import state_ops

    data = tmp_path / "data"
    data.mkdir()
    archive = tmp_path / "archive.tar.gz"
    sidecar = tmp_path / "archive.tar.gz.sha256"
    archive.write_bytes(b"old archive")
    sidecar.write_bytes(b"old digest")
    replace = state_ops.os.replace

    def fail_digest(src, dst):
        if Path(dst) == sidecar:
            raise OSError("fixture digest publication failure")
        return replace(src, dst)

    monkeypatch.setattr(state_ops.os, "replace", fail_digest)
    with pytest.raises(OSError, match="fixture digest publication failure"):
        state_ops.export_state(archive, base_dir=data, config_dir=tmp_path / "cfg")
    # The archive and digest are NOT an atomic pair; caller receives an error.
    assert archive.read_bytes() != b"old archive"
    assert sidecar.read_bytes() == b"old digest"
    assert not list(tmp_path.glob(".archive.tar.gz.sha256.*.tmp"))


def test_export_stages_mutable_non_database_files_before_manifest(tmp_path, monkeypatch):
    import tarfile
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    targets = {
        data / "semantic_memory.json": (b"OLD0", b"NEW0"),
        data / "skills/trusted/skill.txt": (b"OLD1", b"NEW1"),
        cfg / "neural-schema.json": (b"OLD2", b"NEW2"),
    }
    for path, (old, _) in targets.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(old)
    archive = tmp_path / "archive.tar.gz"
    real_hash = state_ops._sha256_file
    raced = set()

    def change_source_after_hash(path):
        digest = real_hash(path)
        for src, (_, new) in targets.items():
            if path.name == src.name and src not in raced:
                src.write_bytes(new)
                raced.add(src)
        return digest

    monkeypatch.setattr(state_ops, "_sha256_file", change_source_after_hash)
    state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    assert raced == set(targets)
    # This must be an internally consistent archive even if the live source
    # changes after its staged bytes have been hashed.
    result = state_ops.import_state(
        archive, dry_run=True, base_dir=tmp_path / "dest", config_dir=tmp_path / "destcfg"
    )
    assert result["verified"] is True
    with tarfile.open(archive, "r:gz") as tf:
        for name, expected in [
            ("data/semantic_memory.json", b"OLD0"),
            ("data/skills/trusted/skill.txt", b"OLD1"),
            ("config/neural-schema.json", b"OLD2"),
        ]:
            member = tf.extractfile(name)
            assert member is not None
            assert member.read() == expected
    for path, (_, new) in targets.items():
        assert path.read_bytes() == new
    assert not (tmp_path / "dest").exists()


def test_source_changing_during_staging_aborts_before_publication(tmp_path, monkeypatch):
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    source = cfg / "neural-schema.json"
    source.write_text("old config")
    archive = tmp_path / "archive.tar.gz"
    sidecar = tmp_path / "archive.tar.gz.sha256"
    archive.write_bytes(b"old archive")
    sidecar.write_bytes(b"old digest")
    copy = state_ops.shutil.copyfileobj

    def mutate_while_copying(src, dst, *args, **kwargs):
        copy(src, dst, *args, **kwargs)
        source.write_text("new config with changed size")

    monkeypatch.setattr(state_ops.shutil, "copyfileobj", mutate_while_copying)
    with pytest.raises(RuntimeError, match="changed during staging"):
        state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    assert archive.read_bytes() == b"old archive"
    assert sidecar.read_bytes() == b"old digest"
    assert source.read_text() == "new config with changed size"


def test_selected_source_replaced_by_symlink_is_not_followed(tmp_path, monkeypatch):
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    source = data / "skills/trusted/skill.txt"
    source.parent.mkdir(parents=True)
    source.write_text("selected")
    unrelated = tmp_path / "unrelated.txt"
    unrelated.write_text("never export this")
    archive = tmp_path / "archive.tar.gz"
    archive.write_bytes(b"old archive")
    collect = state_ops._collect_dir_files

    def replace_after_selection(root, prefix):
        found = collect(root, prefix)
        if any(path == source for path, _ in found):
            source.unlink()
            source.symlink_to(unrelated)
        return found

    monkeypatch.setattr(state_ops, "_collect_dir_files", replace_after_selection)
    with pytest.raises(OSError):
        state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    assert archive.read_bytes() == b"old archive"
    assert unrelated.read_text() == "never export this"
    assert not Path(f"{archive}.sha256").exists()


def test_selected_source_replaced_by_fifo_is_not_opened_blocking(tmp_path, monkeypatch):
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    source = data / "skills/trusted/skill.txt"
    source.parent.mkdir(parents=True)
    source.write_text("selected")
    archive = tmp_path / "archive.tar.gz"
    collect = state_ops._collect_dir_files

    def replace_after_selection(root, prefix):
        found = collect(root, prefix)
        if any(path == source for path, _ in found):
            source.unlink()
            os.mkfifo(source)
        return found

    monkeypatch.setattr(state_ops, "_collect_dir_files", replace_after_selection)
    with pytest.raises(ValueError, match="not a regular file"):
        state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    assert not archive.exists()


def test_staged_non_database_file_preserves_recorded_mode(tmp_path):
    import json
    import tarfile
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    source = cfg / "neural-schema.json"
    source.write_text("{}")
    source.chmod(0o640)
    archive = tmp_path / "archive.tar.gz"
    state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    with tarfile.open(archive, "r:gz") as tf:
        manifest_file = tf.extractfile("MANIFEST.json")
        assert manifest_file is not None
        manifest = json.load(manifest_file)
        entry = next(
            item for item in manifest["files"] if item["arcname"] == "config/neural-schema.json"
        )
        assert entry["mode"] == "0o640"
        assert tf.getmember("config/neural-schema.json").mode == 0o600


def test_busy_export_directory_refuses_before_publication(tmp_path):
    import fcntl
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    archive = tmp_path / "archive.tar.gz"
    sidecar = Path(f"{archive}.sha256")
    archive.write_bytes(b"old archive")
    sidecar.write_bytes(b"old digest")
    lock = tmp_path / ".celina-export.lock"
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    assert archive.read_bytes() == b"old archive"
    assert sidecar.read_bytes() == b"old digest"


def test_overlapping_exports_in_same_directory_do_not_interleave(tmp_path, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    (cfg / "neural-schema.json").write_text("{}")
    first_started, release = threading.Event(), threading.Event()
    copy = state_ops._stage_export_file

    def pause_first(source, destination):
        first_started.set()
        assert release.wait(8)
        return copy(source, destination)

    monkeypatch.setattr(state_ops, "_stage_export_file", pause_first)
    first, second = tmp_path / "one.tar.gz", tmp_path / "two.tar.gz"
    with ThreadPoolExecutor(max_workers=1) as executor:
        job = executor.submit(state_ops.export_state, first, base_dir=data, config_dir=cfg)
        try:
            assert first_started.wait(5)
            with pytest.raises(BlockingIOError):
                state_ops.export_state(second, base_dir=data, config_dir=cfg)
            assert not second.exists()
        finally:
            release.set()
        assert Path(job.result(timeout=10)["archive_path"]) == first
    # Lock remains as a stable inode and is released for a subsequent export.
    assert (tmp_path / ".celina-export.lock").is_file()
    assert (
        Path(state_ops.export_state(second, base_dir=data, config_dir=cfg)["archive_path"])
        == second
    )


def test_export_rejects_symlink_or_archive_colliding_with_lock(tmp_path):
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    protected = tmp_path / "protected"
    protected.write_text("untouched")
    lock = tmp_path / ".celina-export.lock"
    lock.symlink_to(protected)
    with pytest.raises((OSError, ValueError)):
        state_ops.export_state(tmp_path / "a.tar.gz", base_dir=data, config_dir=cfg)
    assert protected.read_text() == "untouched"
    lock.unlink()
    with pytest.raises(ValueError, match="lock"):
        state_ops.export_state(lock, base_dir=data, config_dir=cfg)
    assert not lock.exists()


def test_export_releases_directory_lock_after_failure(tmp_path, monkeypatch):
    import fcntl
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    (cfg / "neural-schema.json").write_text("{}")

    def fail_staging(*_args):
        raise OSError("fixture staging failure")

    monkeypatch.setattr(state_ops, "_stage_export_file", fail_staging)
    with pytest.raises(OSError, match="fixture staging failure"):
        state_ops.export_state(tmp_path / "archive.tar.gz", base_dir=data, config_dir=cfg)
    with (tmp_path / ".celina-export.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_reserved_lock_output_symlink_does_not_replace_its_target(tmp_path):
    import pytest
    from celina_pkg import state_ops

    data, cfg, other = tmp_path / "data", tmp_path / "cfg", tmp_path / "other"
    data.mkdir()
    cfg.mkdir()
    other.mkdir()
    target = other / "valuable"
    target.write_text("untouched")
    (tmp_path / ".celina-export.lock").symlink_to(target)
    with pytest.raises(ValueError, match="lock"):
        state_ops.export_state(tmp_path / ".celina-export.lock", base_dir=data, config_dir=cfg)
    assert target.read_text() == "untouched"


def test_export_cli_reports_busy_without_claiming_success(monkeypatch, capsys, tmp_path):
    from celina_pkg import state_ops

    def busy(*_args, **_kwargs):
        raise BlockingIOError("fixture export lock busy")

    monkeypatch.setattr(state_ops, "export_state", busy)
    assert state_ops.run_cli(["export", str(tmp_path / "archive.tar.gz")]) == 1
    captured = capsys.readouterr()
    assert "export failed" in captured.err.lower()
    assert "lock busy" in captured.err.lower()
    assert "state exported" not in captured.out.lower()


def test_export_archive_is_private_while_writing_under_permissive_umask(tmp_path, monkeypatch):
    import tarfile
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    (cfg / "env").write_text("secret=fixture")
    observed = []
    real_open = tarfile.open

    def checking_open(*args, **kwargs):
        tar = real_open(*args, **kwargs)
        if tar.mode == "w":
            observed.append(os.fstat(tar.fileobj.fileno()).st_mode & 0o777)
        return tar

    monkeypatch.setattr(state_ops.tarfile, "open", checking_open)
    old_umask = os.umask(0o022)
    try:
        state_ops.export_state(
            tmp_path / "archive.tar.gz", include_secrets=True, base_dir=data, config_dir=cfg
        )
    finally:
        os.umask(old_umask)
    assert observed == [0o600]
    assert (tmp_path / "archive.tar.gz").stat().st_mode & 0o777 == 0o600


def test_archive_staging_permission_failure_closes_fd_and_keeps_old_export(tmp_path, monkeypatch):
    import pytest
    from celina_pkg import state_ops

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    archive = tmp_path / "archive.tar.gz"
    sidecar = Path(f"{archive}.sha256")
    archive.write_bytes(b"old archive")
    sidecar.write_bytes(b"old digest")
    opened = []

    def refuse_chmod(fd, _mode):
        opened.append(fd)
        raise OSError("fixture chmod failure")

    monkeypatch.setattr(state_ops.os, "fchmod", refuse_chmod)
    with pytest.raises(OSError, match="fixture chmod failure"):
        state_ops.export_state(archive, base_dir=data, config_dir=cfg)
    assert archive.read_bytes() == b"old archive"
    assert sidecar.read_bytes() == b"old digest"
    assert not list(tmp_path.glob(".archive.tar.gz.*.tmp"))
    assert len(opened) == 1
    with pytest.raises(OSError):
        os.fstat(opened[0])


def test_directory_lock_blocks_separate_export_process(tmp_path):
    import fcntl

    data, cfg = tmp_path / "data", tmp_path / "cfg"
    data.mkdir()
    cfg.mkdir()
    lock = tmp_path / ".celina-export.lock"
    env = dict(os.environ, TEST_ROOT=str(tmp_path), HOME=str(tmp_path / "home"))
    env.pop("SUDO_USER", None)
    env["TARGET_HOME"] = str(tmp_path / "home")
    code = """
import os
from pathlib import Path
from celina_pkg.state_ops import export_state
root = Path(os.environ['TEST_ROOT'])
try:
    export_state(root/'out.tar.gz', base_dir=root/'data', config_dir=root/'cfg')
except BlockingIOError:
    print('locked')
else:
    raise SystemExit('concurrent export was not rejected')
"""
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=10,
        )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "locked" in result.stdout
    assert not (tmp_path / "out.tar.gz").exists()
