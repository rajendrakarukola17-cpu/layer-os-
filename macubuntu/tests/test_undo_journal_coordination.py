"""Cross-process coordination tests for Celina's undo journal."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from celina_pkg import state_ops


def test_busy_process_lock_prevents_recording(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    journal = state_ops.UndoJournal(home / "undo", home)
    journal._ensure_dirs()
    lock = journal.undo_dir / ".journal.lock"
    fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    monkeypatch.setattr(state_ops, "_UNDO_JOURNAL_LOCK_TIMEOUT_SEC", 0.1, raising=False)
    try:
        with pytest.raises(TimeoutError):
            journal.record_before_mutation("write_file", home / "note")
    finally:
        os.close(fd)
    assert not journal.journal_path.exists()
    assert not list(journal.blobs_dir.iterdir())


@pytest.mark.parametrize("kind", ["symlink", "directory", "hardlink", "world-readable"])
def test_unsafe_journal_lock_is_refused(tmp_path, kind):
    home = tmp_path / "home"
    home.mkdir()
    journal = state_ops.UndoJournal(home / "undo", home)
    journal._ensure_dirs()
    lock = journal.undo_dir / ".journal.lock"
    victim = home / "victim"
    victim.write_text("keep")
    if kind == "symlink":
        lock.symlink_to(victim)
    elif kind == "directory":
        lock.mkdir()
    elif kind == "hardlink":
        os.link(victim, lock)
    else:
        lock.write_text("")
        lock.chmod(0o644)
    with pytest.raises((ValueError, OSError)):
        journal.record_before_mutation("write_file", home / "note")
    assert victim.read_text() == "keep"
    assert not journal.journal_path.exists()


def test_pending_actions_are_never_pruned_to_meet_limit(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    journal = state_ops.UndoJournal(home / "undo", home, max_entries=5)
    ids = [journal.record_before_mutation("write_file", home / f"{i}") for i in range(5)]
    with pytest.raises(RuntimeError, match="pending"):
        journal.record_before_mutation("write_file", home / "sixth")
    assert [e["action_id"] for e in journal._load_entries()] == ids


def test_many_processes_do_not_lose_journal_entries(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    journal_dir = home / "undo"
    script = """
import os
from pathlib import Path
from celina_pkg import state_ops
home=Path(os.environ['JOURNAL_TEST_HOME'])
j=state_ops.UndoJournal(home/'undo',home,max_entries=100)
target=home/('file-'+os.environ['INDEX'])
target.write_text('original')
aid=j.record_before_mutation('write_file',target)
target.write_text('new')
j.finalize_mutation(aid,final_path=target)
"""
    env = dict(os.environ, JOURNAL_TEST_HOME=str(home))
    workers = [
        subprocess.Popen(
            [sys.executable, "-c", script],
            env={**env, "INDEX": str(i)},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for i in range(16)
    ]
    for worker in workers:
        out, err = worker.communicate(timeout=20)
        assert worker.returncode == 0, out + err
    entries = json.loads((journal_dir / "journal.json").read_text())
    assert len(entries) == 16
    assert len({entry["action_id"] for entry in entries}) == 16
    assert all(entry["committed"] for entry in entries)
    assert all((journal_dir / "blobs" / entry["blob_file"]).is_file() for entry in entries)


def test_killed_process_releases_journal_lock(tmp_path):
    import time

    home = tmp_path / "home"
    home.mkdir()
    script = """
import os, time
from pathlib import Path
from celina_pkg import state_ops
home=Path(os.environ['JOURNAL_TEST_HOME'])
j=state_ops.UndoJournal(home/'undo',home)
with j._journal_guard():
    (home/'ready').write_text('ready')
    time.sleep(30)
"""
    env = dict(os.environ, JOURNAL_TEST_HOME=str(home))
    child = subprocess.Popen([sys.executable, "-c", script], env=env)
    try:
        deadline = time.monotonic() + 8
        while not (home / "ready").exists():
            assert child.poll() is None
            assert time.monotonic() < deadline
            time.sleep(0.01)
        child.kill()
        child.wait(timeout=5)
        journal = state_ops.UndoJournal(home / "undo", home)
        journal.record_before_mutation("write_file", home / "note")
        assert journal.journal_path.is_file()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


def test_committed_entries_can_be_pruned_without_dropping_pending(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    journal = state_ops.UndoJournal(home / "undo", home, max_entries=5)
    pending = journal.record_before_mutation("write_file", home / "pending")
    old = journal.record_before_mutation("write_file", home / "old")
    (home / "old").write_text("after")
    journal.finalize_mutation(old, final_path=home / "old")
    for i in range(3):
        journal.record_before_mutation("write_file", home / f"pending-{i}")
    newest = journal.record_before_mutation("write_file", home / "newest")
    ids = {e["action_id"] for e in journal._load_entries()}
    assert pending in ids and newest in ids and old not in ids


def test_failed_action_keeps_recovery_metadata_and_is_visible(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    home.mkdir()
    journal = state_ops.UndoJournal(home / "undo", home)
    target = home / "file"
    target.write_text("before")
    aid = journal.record_before_mutation("edit_file", target)
    target.write_text("partially changed")
    journal.finalize_mutation(aid, succeeded=False)
    entries = journal._load_entries()
    assert len(entries) == 1
    assert entries[0]["action_id"] == aid
    assert entries[0]["failed"] is True and not entries[0]["committed"]
    assert (journal.blobs_dir / entries[0]["blob_file"]).read_text() == "before"
    assert not journal.undo_action(aid)[0]
    monkeypatch.setattr(state_ops, "_DEFAULT_UNDO_JOURNAL", journal)
    assert state_ops.run_cli(["undo", "--list"]) == 0
    out = capsys.readouterr().out
    assert aid in out and "FAILED" in out and "manual" in out.lower()


def test_pending_action_is_visible_but_not_automatically_undone(tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    home.mkdir()
    journal = state_ops.UndoJournal(home / "undo", home)
    aid = journal.record_before_mutation("write_file", home / "file")
    monkeypatch.setattr(state_ops, "_DEFAULT_UNDO_JOURNAL", journal)
    assert state_ops.run_cli(["undo", "--list"]) == 0
    out = capsys.readouterr().out
    assert aid in out and "PENDING" in out
    assert not journal.undo_action(aid)[0]


@pytest.mark.parametrize("operation", ["finalize", "list", "undo"])
def test_busy_lock_excludes_other_journal_operations(tmp_path, monkeypatch, operation):
    home = tmp_path / "home"
    home.mkdir()
    journal = state_ops.UndoJournal(home / "undo", home)
    target = home / "note"
    target.write_text("before")
    aid = journal.record_before_mutation("write_file", target)
    target.write_text("after")
    journal.finalize_mutation(aid, final_path=target)
    prior = journal.journal_path.read_bytes()
    fd = os.open(journal.undo_dir / ".journal.lock", os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX)
    monkeypatch.setattr(state_ops, "_UNDO_JOURNAL_LOCK_TIMEOUT_SEC", 0.05)
    try:
        with pytest.raises(TimeoutError):
            if operation == "finalize":
                journal.finalize_mutation(aid)
            elif operation == "list":
                journal.list_actions()
            else:
                journal.undo_action(aid)
    finally:
        os.close(fd)
    assert journal.journal_path.read_bytes() == prior
    assert target.read_text() == "after"
