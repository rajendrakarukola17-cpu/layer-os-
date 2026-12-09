"""Undo must not destroy files modified after a recorded mutation."""
from pathlib import Path

import pytest

from celina_pkg import state_ops


@pytest.fixture
def journal(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    return state_ops.UndoJournal(undo_dir=home / ".undo", home_root=home, max_entries=5)


def change(journal, name="file", *, original="before"):
    target = journal.home_root / name
    if original is not None:
        target.write_text(original)
    aid = journal.record_before_mutation("write_file", target)
    target.write_text("after")
    journal.finalize_mutation(aid, final_path=target)
    return target, aid


@pytest.mark.parametrize("original", [None, "before"])
def test_undo_refuses_later_edits_to_new_or_existing_file(journal, original):
    target, aid = change(journal, original=original)
    target.write_text("later work")
    ok, message = journal.undo_action(aid)
    assert not ok, message
    assert target.read_text() == "later work"
    assert not journal.list_actions()[0]["undone"]


def test_undo_rejects_explicit_uncommitted_action(journal):
    target = journal.home_root / "pending"
    target.write_text("original")
    aid = journal.record_before_mutation("edit_file", target)
    target.write_text("in progress")
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert target.read_text() == "in progress"


def test_undo_refuses_recreated_trashed_file(journal):
    target = journal.home_root / "trashed"
    target.write_text("original")
    aid = journal.record_before_mutation("trash_file", target)
    target.unlink()
    journal.finalize_mutation(aid)
    target.write_text("new important file")
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert target.read_text() == "new important file"


def test_undo_restores_unchanged_trashed_file(journal):
    target = journal.home_root / "trashed"
    target.write_text("original")
    aid = journal.record_before_mutation("trash_file", target)
    target.unlink()
    journal.finalize_mutation(aid)
    ok, message = journal.undo_action(aid)
    assert ok, message
    assert target.read_text() == "original"


def test_move_undo_refuses_later_destination_edit(journal):
    source, dest = journal.home_root / "source", journal.home_root / "dest"
    source.write_text("source")
    aid = journal.record_before_mutation("move_file", source, dst_path=dest)
    source.rename(dest)
    journal.finalize_mutation(aid, final_path=dest)
    dest.write_text("later work")
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert not source.exists() and dest.read_text() == "later work"


def test_move_undo_checks_overwritten_destination_backup_before_moving(journal):
    source, dest = journal.home_root / "source", journal.home_root / "dest"
    source.write_text("source")
    dest.write_text("old dest")
    aid = journal.record_before_mutation("move_file", source, dst_path=dest)
    source.replace(dest)
    journal.finalize_mutation(aid, final_path=dest)
    entry = journal.list_actions()[0]
    (journal.blobs_dir / entry["dst_blob_file"]).write_text("corrupt")
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert not source.exists() and dest.read_text() == "source"


def test_missing_post_digest_fails_closed(journal):
    target, aid = change(journal)
    entries = journal._load_entries()
    entries[0]["post_sha256"] = None
    journal._save_entries(entries)
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert target.read_text() == "after"


def test_undo_refuses_retargeted_symlink(journal):
    target, aid = change(journal)
    target.unlink()
    other = journal.home_root / "other"
    other.write_text("after")
    target.symlink_to(other)
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert target.is_symlink() and other.read_text() == "after"


def test_unchanged_regular_file_undo_still_works(journal):
    target, aid = change(journal)
    ok, message = journal.undo_action(aid)
    assert ok, message
    assert target.read_text() == "before"


def test_move_undo_refuses_missing_backup_before_touching_either_file(journal):
    source, dest = journal.home_root / "source", journal.home_root / "dest"
    source.write_text("source")
    dest.write_text("old dest")
    aid = journal.record_before_mutation("move_file", source, dst_path=dest)
    source.replace(dest)
    journal.finalize_mutation(aid, final_path=dest)
    entry = journal.list_actions()[0]
    (journal.blobs_dir / entry["dst_blob_file"]).unlink()
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert not source.exists() and dest.read_text() == "source"


def test_missing_post_file_does_not_recreate_old_content(journal):
    target, aid = change(journal)
    target.unlink()
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert not target.exists()


def test_directory_undo_is_refused(journal):
    source, dest = journal.home_root / "source", journal.home_root / "dest"
    source.mkdir()
    (source / "child").write_text("data")
    aid = journal.record_before_mutation("move_file", source, dst_path=dest)
    source.rename(dest)
    journal.finalize_mutation(aid, final_path=dest)
    ok, _ = journal.undo_action(aid)
    assert not ok
    assert not source.exists() and (dest / "child").read_text() == "data"


@pytest.mark.legacy_in_process
def test_real_write_tool_undo_refuses_subsequent_user_edit(journal, monkeypatch):
    from celina_pkg import config, tools

    monkeypatch.setattr(config, "HOME", journal.home_root)
    monkeypatch.setattr(config, "BACKUPS_DIR", journal.home_root / ".backups")
    monkeypatch.setattr(state_ops, "_DEFAULT_UNDO_JOURNAL", journal)
    target = journal.home_root / "document.txt"
    target.write_text("original")
    result = tools.write_file(str(target), "generated", approval_cb=lambda *_: True)
    assert "[undo: act_" in result, result
    target.write_text("user's later work")
    ok, _ = journal.undo_action()
    assert not ok
    assert target.read_text() == "user's later work"


def test_prune_publication_failure_preserves_referenced_backup(journal, monkeypatch):
    entries = []
    for i in range(5):
        target, aid = change(journal, name=f"file{i}")
        entries.append((target, aid))
    before = journal._load_entries()
    first_blob = journal.blobs_dir / before[0]["blob_file"]
    assert first_blob.is_file()

    def fail(*_args, **_kwargs):
        raise OSError("injected journal failure")

    monkeypatch.setattr(state_ops, "_atomic_write_json", fail)
    with pytest.raises(OSError, match="injected"):
        change(journal, name="sixth")
    assert journal._load_entries() == before
    assert first_blob.is_file()


def test_failed_finalization_publication_failure_preserves_backup(journal, monkeypatch):
    target = journal.home_root / "pending"
    target.write_text("original")
    aid = journal.record_before_mutation("edit_file", target)
    before = journal._load_entries()
    blob = journal.blobs_dir / before[0]["blob_file"]

    def fail(*_args, **_kwargs):
        raise OSError("injected journal failure")

    monkeypatch.setattr(state_ops, "_atomic_write_json", fail)
    with pytest.raises(OSError, match="injected"):
        journal.finalize_mutation(aid, succeeded=False)
    assert journal._load_entries() == before
    assert blob.is_file()


@pytest.mark.parametrize("content", ['{broken', '{}'])
def test_corrupt_journal_not_silently_replaced(journal, content):
    journal._ensure_dirs()
    journal.journal_path.write_text(content)
    target = journal.home_root / "existing"
    target.write_text("original")
    with pytest.raises((ValueError, OSError)):
        journal.record_before_mutation("edit_file", target)
    assert journal.journal_path.read_text() == content
    assert target.read_text() == "original"


def test_pruned_and_failed_action_blobs_are_retained(journal):
    for i in range(5):
        change(journal, name=f"saved{i}")
    first = journal._load_entries()[0]
    first_blob = journal.blobs_dir / first["blob_file"]
    change(journal, name="newest")
    assert first["action_id"] not in {e["action_id"] for e in journal._load_entries()}
    assert first_blob.is_file()

    target = journal.home_root / "failed"
    target.write_text("pre-action")
    aid = journal.record_before_mutation("edit_file", target)
    entry = next(e for e in journal._load_entries() if e["action_id"] == aid)
    failed_blob = journal.blobs_dir / entry["blob_file"]
    journal.finalize_mutation(aid, succeeded=False)
    assert failed_blob.is_file()
