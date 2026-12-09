"""Legacy installer interruption record and narrow pre-publication recovery.

The installer must hold its exclusive .install.lock for all mutating commands.
This is not a complete transaction: backups are not coordinated snapshots, old
processes and direct writers can bypass the lock, and app/data/schema changes
cannot be safely undone here. Recovery remains narrowly bounded and advisory.
"""
from __future__ import annotations

import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

NAME = ".install-transaction.json"
FORMAT_V1 = "celina.legacy-install.v1"
FORMAT = "celina.legacy-install.v2"
BACKUP = re.compile(r"\.venv-backup\.[A-Za-z0-9]{8}\Z")
STAGE = re.compile(r"\.app-publication\.[A-Za-z0-9]{8}\Z")
MAX_RECORD = 4096


def _root(root: Path) -> Path:
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts or root.is_symlink() or not root.is_dir():
        raise ValueError("Install root must be an existing absolute non-symlink directory")
    return root


def _identity(path: Path) -> list[int] | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"Expected a non-symlink directory: {path}")
    return [info.st_dev, info.st_ino]


def _boot() -> str:
    boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f-]{36}", boot):
        raise ValueError("Cannot verify the current boot identity")
    return boot


def _sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_all(fd: int, data: bytes) -> None:
    while data:
        written = os.write(fd, data)
        if written <= 0:
            raise OSError("Short transaction record write")
        data = data[written:]


def _encode(record: dict) -> bytes:
    raw = (json.dumps(record, sort_keys=True) + "\n").encode("utf-8")
    if len(raw) > MAX_RECORD:
        raise ValueError("Transaction record is too large")
    return raw


def _valid_identity(value: object) -> bool:
    return value is None or (isinstance(value, list) and len(value) == 2 and
                             all(type(v) is int and v >= 0 for v in value))


def _read(root: Path) -> dict:
    fd = os.open(root / NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size > MAX_RECORD or info.st_nlink != 1 or
                info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
            raise ValueError("Interrupted-install record is not a private owned regular file")
        data = b""
        while len(data) <= MAX_RECORD:
            piece = os.read(fd, MAX_RECORD + 1 - len(data))
            if not piece:
                break
            data += piece
        if len(data) > MAX_RECORD:
            raise ValueError("Interrupted-install record is too large")
    finally:
        os.close(fd)
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate interrupted-install record key")
            result[key] = value
        return result

    record = json.loads(data, object_pairs_hook=unique)
    common = {"format", "phase", "boot", "app", "live", "backup", "snapshot"}
    if (not isinstance(record, dict) or
            not ((record.get("format") == FORMAT_V1 and set(record) == common) or
                 (record.get("format") == FORMAT and set(record) == common | {"stage", "stage_identity"})) or
            record.get("phase") not in ("venv", "publishing") or
            not isinstance(record.get("boot"), str) or re.fullmatch(r"[0-9a-f-]{36}", record["boot"]) is None or
            not _valid_identity(record.get("app")) or not _valid_identity(record.get("live")) or
            not _valid_identity(record.get("snapshot"))):
        raise ValueError("Interrupted-install record is invalid")
    if record["format"] == FORMAT:
        if (not isinstance(record["stage"], str) or STAGE.fullmatch(record["stage"]) is None or
                not _valid_identity(record["stage_identity"]) or record["stage_identity"] is None or
                record["stage_identity"] == record["app"]):
            raise ValueError("Interrupted-install stage metadata is invalid")
    backup = record["backup"]
    if backup is None:
        if record["live"] is not None or record["snapshot"] is not None:
            raise ValueError("Interrupted-install backup metadata is inconsistent")
    elif (not isinstance(backup, str) or BACKUP.fullmatch(backup) is None or
          record["live"] is None or record["snapshot"] is None or record["live"] == record["snapshot"]):
        raise ValueError("Interrupted-install backup metadata is invalid")
    return record


def begin(root: Path, backup_arg: str, stage_arg: str) -> None:
    root = _root(root)
    backup = None if backup_arg == "-" else Path(backup_arg)
    live = _identity(root / "venv")
    if backup is None:
        if live is not None:
            raise ValueError("Existing venv requires a completed backup")
        name, snapshot = None, None
    else:
        if backup.parent != root or BACKUP.fullmatch(backup.name) is None:
            raise ValueError("Backup must be a managed sibling directory")
        if _identity(backup) is None:
            raise ValueError("Backup directory is missing")
        name, snapshot = backup.name, _identity(backup / "venv")
        if live is None or snapshot is None or live == snapshot:
            raise ValueError("Venv and backup must be distinct existing directories")
    stage = Path(stage_arg)
    if stage.parent != root or STAGE.fullmatch(stage.name) is None:
        raise ValueError("Stage must be a managed sibling directory")
    stage_identity = _identity(stage)
    app_identity = _identity(root / "app")
    if stage_identity is None or stage_identity == app_identity:
        raise ValueError("Stage must be a distinct existing directory")
    record = {"format": FORMAT, "phase": "venv", "boot": _boot(),
              "app": app_identity, "live": live,
              "backup": name, "snapshot": snapshot,
              "stage": stage.name, "stage_identity": stage_identity}
    fd = os.open(root / NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        _write_all(fd, _encode(record))
        os.fsync(fd)
    finally:
        os.close(fd)
    _sync_dir(root)


def mark_publishing(root: Path) -> None:
    root = _root(root)
    record = _read(root)
    if record["phase"] != "venv" or record["boot"] != _boot():
        raise ValueError("Unexpected interrupted-install phase or boot")
    if _identity(root / "app") != record["app"] or os.path.lexists(root / "current"):
        raise ValueError("App or layout changed before publication")
    if record["format"] == FORMAT and _identity(root / record["stage"]) != record["stage_identity"]:
        raise ValueError("Staged app identity changed before publication")
    if record["backup"] is not None:
        holder = root / record["backup"]
        if (_identity(holder) is None or _identity(root / "venv") != record["live"] or
                _identity(holder / "venv") != record["snapshot"]):
            raise ValueError("Venv or backup identity changed before publication")
    elif _identity(root / "venv") is None:
        raise ValueError("New venv is missing before publication")
    record["phase"] = "publishing"
    fd, temporary = tempfile.mkstemp(prefix=".install-transaction-stage.", dir=root)
    try:
        try:
            _write_all(fd, _encode(record))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, root / NAME)
        _sync_dir(root)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def finish(root: Path) -> None:
    root = _root(root)
    record = _read(root)
    if record["phase"] != "publishing" or record["boot"] != _boot():
        raise ValueError("Unexpected interrupted-install phase or boot")
    os.unlink(root / NAME)
    _sync_dir(root)


def _restore(snapshot: Path, live: Path) -> None:
    path = Path(__file__).with_name("atomic_app_publish.py")
    if path.is_symlink() or not path.is_file():
        raise ValueError("Atomic venv recovery helper is missing or unsafe")
    spec = importlib.util.spec_from_file_location("celina_atomic_publisher", path)
    if spec is None or spec.loader is None:
        raise ValueError("Atomic venv recovery helper is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.restore_venv(snapshot, live)


def _publication(root: Path, record: dict) -> str:
    if record["phase"] == "venv":
        return "not-started"
    if record["format"] == FORMAT_V1:
        return "unknown-v1"
    try:
        app = _identity(root / "app")
        stage = _identity(root / record["stage"])
    except (OSError, ValueError):
        return "ambiguous"
    if app == record["app"] and stage == record["stage_identity"]:
        return "not-exchanged"
    if app == record["stage_identity"] and stage == record["app"]:
        return "exchanged"
    return "ambiguous"


def inspect(root: Path) -> dict:
    root = _root(root)
    fd = os.open(root / ".install.lock", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        current = os.stat(root / ".install.lock", follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or not stat.S_ISREG(current.st_mode) or
                (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino)):
            raise ValueError("Inspection lock is invalid")
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("Inspection lock is busy or unavailable") from exc
        record = _read(root)
        report = {"format": record["format"], "phase": record["phase"],
                  "boot_matches": record["boot"] == _boot(),
                  "app_publication": _publication(root, record),
                  "stage": record.get("stage"),
                  "advisory": "Identities do not verify contents, durability or stopped writers."}
        current = os.stat(root / ".install.lock", follow_symlinks=False)
        if not stat.S_ISREG(current.st_mode) or (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
            raise ValueError("Inspection lock changed")
        return report
    finally:
        os.close(fd)


def recover(root: Path) -> None:
    root = _root(root)
    record = _read(root)
    if record["phase"] != "venv":
        raise ValueError("App publication may have started or its durability is uncertain; early recovery is refused")
    if record["boot"] != _boot():
        raise ValueError("Different boot; venv copy durability is unknown, review manually")
    if _identity(root / "app") != record["app"]:
        raise ValueError("App identity changed; refusing automatic early recovery")
    if os.path.lexists(root / "current"):
        raise ValueError("Managed layout appeared; refusing automatic early recovery")
    if record["backup"] is None or record["live"] is None or record["snapshot"] is None:
        raise ValueError("No prior venv copy is available; review interrupted first install manually")
    holder = root / record["backup"]
    if _identity(holder) is None:
        raise ValueError("Venv backup directory is missing")
    live, snapshot = root / "venv", holder / "venv"
    actual = (_identity(live), _identity(snapshot))
    before = (record["live"], record["snapshot"])
    after = (record["snapshot"], record["live"])
    if actual == before:
        _restore(snapshot, live)
    elif actual != after:
        raise ValueError("Venv identities changed; refusing automatic early recovery")
    # Also sync if a previous attempt exchanged names but failed afterward.
    _sync_dir(holder)
    _sync_dir(root)
    if ((_identity(live), _identity(snapshot)) != after or
            _identity(root / "app") != record["app"] or _read(root) != record):
        raise ValueError("Paths or record changed during recovery; review both venv trees")
    os.unlink(root / NAME)
    _sync_dir(root)


def _require_install_lock(root: Path, raw_fd: str) -> None:
    root = _root(root)
    fd = int(raw_fd)
    info = os.fstat(fd)
    current = os.stat(root / ".install.lock", follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or not stat.S_ISREG(current.st_mode) or
            (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino)):
        raise ValueError("Inherited installer lock does not match the lock path")
    # Reacquiring through the same inherited open-file description confirms or
    # obtains exclusive ownership. A separate busy holder makes this fail.
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "inspect":
            print(json.dumps(inspect(Path(argv[1])), sort_keys=True))
        elif len(argv) == 5 and argv[0] == "begin":
            _require_install_lock(Path(argv[1]), argv[4])
            begin(Path(argv[1]), argv[2], argv[3])
        elif len(argv) == 3 and argv[0] in ("publishing", "finish", "recover"):
            _require_install_lock(Path(argv[1]), argv[2])
            if argv[0] == "publishing":
                mark_publishing(Path(argv[1]))
            elif argv[0] == "finish":
                finish(Path(argv[1]))
            else:
                recover(Path(argv[1]))
        else:
            print("usage: install_transaction.py inspect ROOT | begin ROOT BACKUP STAGE LOCK_FD | publishing|finish|recover ROOT LOCK_FD", file=sys.stderr)
            return 2
    except (OSError, ValueError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"Interrupted-install record: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
