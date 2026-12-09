"""EXPERIMENTAL journaled install-publish coordinator — not wired in.

Layers a transaction journal over the existing release primitives
(``release_prepare`` builds generations, ``release_switch.activate``
flips the ``current`` pointer under the install lock) so a publish can
be interrupted at any point and later classified/recovered:

    prepared ──► publishing ──► committed
                      │
                      └──► rolled_back (only before commit)

Journal records live in ``<root>/transactions/<txid>.json``
(checksummed, atomic replace). ``recover`` is read-only classification;
``rollback`` flips the pointer back only from ``publishing``;
``commit_verify`` marks ``committed`` after re-validating the pointed
generation. After commit there is no rollback here (forward-fix only).

Explicit limitations (do not mistake this for a transactional installer):
- Without a gate, a single-controller assumption applies: journal
  transitions are not flock-serialized (``activate`` serializes only
  the flip). With ``gate=`` + ``controller_id`` (a
  ``SharedAdmissionGate`` rooted at the same directory), publish /
  rollback / commit_verify run inside ``maintenance_exclusion`` —
  journal writes and the flip (via ``_activate_locked``) are serialized
  under the real install+writer flocks, and a second publisher fails
  fast instead of interleaving journals. ``recover`` stays read-only
  and ungated by design (classification must work after a crash).
- Directory fsync is best-effort; power-loss durability of the journal
  or pointer beyond what ``release_switch`` already guarantees is not
  claimed. Pointer-vs-journal ordering races on power loss can leave
  states this prototype classifies as needs-verify — by design.
- Rolling the pointer back does not roll back data the new generation
  may have written after activation (schema/data migration is a
  separate protocol). Commit is an operator decision point.
- Generations must already be prepared and READY (via
  ``release_prepare``); this module never builds, migrates legacy
  layouts, or touches services. ``activate`` still refuses legacy
  ``app``/``venv`` coexistence.
- ``crash_hook`` is a test fault-injection seam, not a runtime feature.

Nothing in production imports this module.
"""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import nullcontext
import re
import tempfile
import time
from pathlib import Path

from . import release_switch

_FORMAT = "celina.install-tx.prototype.v1"
_PHASES = {"prepared", "publishing", "committed", "rolled_back"}
_TXID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")


class InstallTxError(RuntimeError):
    """Transaction journal or protocol refusal (fail closed)."""


def _checksum(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(canonical).hexdigest()


def _sync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass  # best-effort on platforms without directory fsync


def _write_journal(root: Path, record: dict) -> dict:
    payload = {k: v for k, v in record.items() if k != "checksum"}
    payload["format"] = _FORMAT
    payload["updated_at"] = time.time()
    payload["checksum"] = _checksum(payload)
    tx_dir = root / "transactions"
    tx_dir.mkdir(parents=True, exist_ok=True)
    target = tx_dir / f"{record['txid']}.json"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{record['txid']}.", suffix=".tmp", dir=tx_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, target)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
    _sync_dir(tx_dir)
    return payload


def _validate(payload: object) -> dict:
    if not isinstance(payload, dict) or payload.get("format") != _FORMAT:
        raise InstallTxError("transaction journal has wrong format")
    checksum = payload.get("checksum")
    body = {k: v for k, v in payload.items() if k != "checksum"}
    if not isinstance(checksum, str) or _checksum(body) != checksum:
        raise InstallTxError("transaction journal checksum mismatch (torn or tampered)")
    txid = payload.get("txid")
    generation = payload.get("generation")
    phase = payload.get("phase")
    boot_id = payload.get("boot_id")
    previous = payload.get("previous")
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError("transaction journal has invalid txid")
    if not (isinstance(generation, str) and _ID.fullmatch(generation)):
        raise InstallTxError("transaction journal has invalid generation")
    if phase not in _PHASES:
        raise InstallTxError(f"transaction journal has unknown phase {phase!r}")
    if not isinstance(boot_id, str) or not boot_id:
        raise InstallTxError("transaction journal has invalid boot_id")
    if previous is not None and not (isinstance(previous, str) and _ID.fullmatch(previous)):
        raise InstallTxError("transaction journal has invalid previous")
    return payload


def _read_journal(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InstallTxError(f"unreadable transaction journal {path.name}: {exc}") from exc
    return _validate(payload)


def _latest_journal(root: Path, generation: str) -> dict | None:
    tx_dir = root / "transactions"
    if not tx_dir.is_dir():
        return None
    candidates = []
    for path in sorted(tx_dir.glob("*.json")):
        journal = _read_journal(path)
        if journal["generation"] == generation:
            candidates.append(journal)
    if not candidates:
        return None
    return max(candidates, key=lambda j: (float(j.get("updated_at", 0)), j["txid"]))


def _current_name(root: Path) -> str | None:
    active = release_switch.resolve_active(root)
    return active.name if active else None


def _hook(crash_hook, point: str) -> None:
    if crash_hook is not None:
        crash_hook(point)


def _gate_context(root: Path, gate, controller_id):
    """Admission-gate serialization context for journal transitions.

    Without a gate this is a nullcontext and the caller accepts the
    documented single-controller assumption. With a gate, the whole
    publish/rollback/commit runs inside ``maintenance_exclusion``
    (admission check + install/writer flocks held), so a second
    publisher fails fast on the nonblocking install flock instead of
    interleaving journals. The gate root must resolve to the publish
    root (root reconciliation), else InstallTxError before any write.
    """
    if gate is None:
        if controller_id is not None:
            raise InstallTxError("controller_id requires a gate")
        return nullcontext()
    if controller_id is None:
        raise InstallTxError("gate requires controller_id")
    gate_root = getattr(gate, "root", None)
    if gate_root is None or Path(gate_root).resolve() != root.resolve():
        raise InstallTxError("gate root does not match publish root; refusing")
    return gate.maintenance_exclusion(controller_id)


def publish(root: Path, name: str, *, txid: str, boot_id: str, crash_hook=None,
            gate=None, controller_id: str | None = None) -> dict:
    """Journal and publish one prepared generation, then commit it.

    Crash points (``crash_hook`` receives os-style point names):
    ``after_journal``, ``after_journal_publishing``, ``after_pointer``,
    ``before_commit``. Any hook exception propagates, leaving the
    journal at the last completed phase for ``recover`` to classify.

    With ``gate`` (a SharedAdmissionGate) + ``controller_id``, every
    journal transition and the pointer flip run inside
    ``maintenance_exclusion``; the flip uses
    ``release_switch._activate_locked`` because the install lock is
    already held. Without a gate, ``activate`` takes that lock itself
    and journal transitions rely on the single-controller assumption.
    """
    root = release_switch._check_root(root)
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError(f"invalid transaction id: {txid!r}")
    with _gate_context(root, gate, controller_id):
        if (root / "transactions" / f"{txid}.json").exists():
            raise InstallTxError(f"transaction {txid!r} already exists")
        candidate = release_switch._release(root, name)  # validates READY layout
        previous = _current_name(root)
        if previous == name:
            raise InstallTxError(f"generation {name!r} is already current")
        record = {
            "txid": txid,
            "generation": candidate.name,
            "previous": previous,
            "phase": "prepared",
            "boot_id": boot_id,
            "created_at": time.time(),
        }
        _write_journal(root, record)
        _hook(crash_hook, "after_journal")
        record["phase"] = "publishing"
        _write_journal(root, record)
        _hook(crash_hook, "after_journal_publishing")
        if gate is not None:
            release_switch._activate_locked(root, name)
        else:
            release_switch.activate(root, name)
        _hook(crash_hook, "after_pointer")
        if _current_name(root) != name:
            raise InstallTxError("pointer did not move to the published generation")
        release_switch._release(root, name)  # re-validate before commit
        _hook(crash_hook, "before_commit")
        record["phase"] = "committed"
        return _write_journal(root, record)


def commit_verify(root: Path, name: str, *, boot_id: str,
                  gate=None, controller_id: str | None = None) -> dict:
    """Mark a flipped-but-unverified publish committed after validation."""
    root = release_switch._check_root(root)
    with _gate_context(root, gate, controller_id):
        journal = _latest_journal(root, name)
        if journal is None:
            raise InstallTxError(f"no transaction journal for generation {name!r}")
        if journal["boot_id"] != boot_id:
            raise InstallTxError("transaction journal is from a different boot; refusing")
        if journal["phase"] != "publishing":
            raise InstallTxError(f"cannot commit-verify from phase {journal['phase']}")
        if _current_name(root) != name:
            raise InstallTxError("pointer is not at the published generation")
        release_switch._release(root, name)
        journal["phase"] = "committed"
        return _write_journal(root, journal)


def rollback(root: Path, name: str, *, boot_id: str,
             gate=None, controller_id: str | None = None) -> dict:
    """Flip the pointer back, only while the transaction is uncommitted."""
    root = release_switch._check_root(root)
    with _gate_context(root, gate, controller_id):
        journal = _latest_journal(root, name)
        if journal is None:
            raise InstallTxError(f"no transaction journal for generation {name!r}")
        if journal["boot_id"] != boot_id:
            raise InstallTxError("transaction journal is from a different boot; refusing")
        if journal["phase"] != "publishing":
            raise InstallTxError(
                f"rollback is only allowed before commit (phase={journal['phase']}); "
                "after commit use forward-fix, not pointer rollback")
        if _current_name(root) != name:
            raise InstallTxError("pointer is not at the published generation; nothing to roll back")
        previous = journal["previous"]
        if previous is None:
            if gate is not None:
                # Install lock already held by maintenance_exclusion.
                link = root / "current"
                if not link.is_symlink() or os.readlink(link) != f"releases/{name}":
                    raise InstallTxError("current pointer does not name the published generation")
                link.unlink()
                _sync_dir(root)
            else:
                with release_switch._install_lock(root):
                    link = root / "current"
                    if not link.is_symlink() or os.readlink(link) != f"releases/{name}":
                        raise InstallTxError("current pointer does not name the published generation")
                    link.unlink()
                    _sync_dir(root)
        elif gate is not None:
            release_switch._activate_locked(root, previous)
        else:
            release_switch.activate(root, previous)
        journal["phase"] = "rolled_back"
        return _write_journal(root, journal)


def recover(root: Path, name: str, *, boot_id: str) -> dict:
    """Classify a generation's transaction state. Read-only."""
    root = release_switch._check_root(root)
    current = _current_name(root)
    journal = _latest_journal(root, name)
    if journal is None:
        return {"status": "no-transaction", "txid": None, "generation": name,
                "phase": None, "previous": None, "current": current}
    base = {"txid": journal["txid"], "generation": name, "phase": journal["phase"],
            "previous": journal["previous"], "current": current}
    if journal["boot_id"] != boot_id:
        return {"status": "different-boot", **base}
    phase = journal["phase"]
    if phase == "prepared":
        status = "needs-verify" if current == name else "prepared-not-published"
    elif phase == "publishing":
        status = "needs-verify" if current == name else "aborted-not-flipped"
    elif phase == "committed":
        status = "committed" if current == name else "committed-pointer-moved"
    else:  # rolled_back
        status = "rolled-back"
    return {"status": status, **base}


__all__ = [
    "InstallTxError",
    "commit_verify",
    "publish",
    "recover",
    "rollback",
]
