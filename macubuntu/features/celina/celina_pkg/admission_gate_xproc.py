"""EXPERIMENTAL cross-process admission prototype — not wired into runtime.

V2 of the admission state machine (see admission_gate.py for V1 and
docs/PHASE1_ADMISSION_PROTOCOL_DESIGN.md): shared state lives in files
under one root directory, and every operation runs under an exclusive
flock on ``.admission.lock`` so check-and-register is atomic across
cooperating processes:

- ``record.json``       state label (same checksummed format as V1)
- ``participants.json`` enrolled participant ids
- ``active.json``       admission tokens -> {participant, pid, boot_id}
- ``restart_tokens.json`` restart-token hashes -> {service, generation,
  boot_id, expiry, status} (raw tokens are never persisted)

Explicit limitations (do not mistake this for a barrier):
- Only cooperating processes using this module and the same root/boot
  participate. Direct Python, old binaries, and non-cooperating writers
  are invisible — the same caveat as writer_gate.
- Tokens held by a killed process leak until an operator/controller
  calls ``prune_stale``. Liveness is ``os.kill(pid, 0)``: PID reuse can
  make a dead holder look alive (fail-closed: exclusion stays denied)
  and a reused PID that happens to be dead-looking is not expected;
  pruning is a controller-authorized manual action, never automatic.
- Controller ownership records the claimant pid (``controller_pid``).
  A dead controller in OPEN state may be taken over via
  ``claim_controller``; a dead controller mid-close (non-OPEN) must go
  through ``recover_controller``, which lands in REVIEW — recovery
  never resumes an interrupted close or reopens implicitly. A live
  recorded controller pid blocks both takeover and recovery.
- ``verified`` remains a caller oracle. ``maintenance_exclusion``
  holds the real install + writer flocks in that order with the
  admission flock held across check+acquire (see its docstring);
  roots must match the installer's, and production wiring must still
  reconcile the launcher's shared install lock and restart paths
  before any real use.
- Selective restart: after maintenance completes, the controller
  issues single-use tokens bound to service + generation + boot +
  expiry (only hashes persist). The restarted service presents its
  token at startup; reopening is blocked while any token is
  outstanding (issued, unconsumed, unrevoked — including expired).
  This authenticates *that the controller issued this restart*, not
  service health; production wiring still needs a protected channel
  for token delivery and health evidence beyond the oracle flag.
- Pre-import enrollment (the config.py import-side-effects gap) is not
  addressed here; that needs a protected-file change with approval.
- Directory fsync is best-effort; same-boot rollback to an older valid
  record remains undetectable (see PHASE1_ADMISSION_PROTOCOL_DESIGN.md).

Nothing in production imports this module.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Iterator

from . import release_switch, writer_gate
from .admission_gate import (
    _FORMAT,
    CLOSING,
    EXCLUSION,
    OPEN,
    REVIEW,
    AdmissionClosed,
    AdmissionError,
    NotEnrolled,
    StaleOrCorruptRecord,
    WrongController,
    _checksum,
)

_RECORD = "record.json"
_PARTICIPANTS = "participants.json"
_ACTIVE = "active.json"
_TOKENS = "restart_tokens.json"
_LOCK = ".admission.lock"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StaleOrCorruptRecord(f"unreadable {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise StaleOrCorruptRecord(f"{path.name} is not a JSON object")
    return data


def _write_json_atomic(path: Path, payload: dict) -> None:
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    with tmp.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(payload, sort_keys=True) + "\n")
        stream.flush()
        try:
            os.fsync(stream.fileno())
        except OSError:
            pass  # best-effort; see module limitations
    tmp.replace(path)


def _pid_alive(pid: object) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by someone else
    except OSError:
        return False
    return True


class SharedAdmissionGate:
    """Flock-guarded admission state machine shared across processes."""

    @property
    def root(self) -> Path:
        """The gate root directory (also the install/writer lock root)."""
        return self._root

    def __init__(
        self,
        root: Path,
        *,
        boot_id: str,
        expected_install_root: Path | None = None,
    ) -> None:
        self._root = Path(root)
        if expected_install_root is not None:
            # Root reconciliation: the gate root, install lock, and
            # writer lease must all live under the *same* directory the
            # installer actually uses. A gate rooted elsewhere would
            # coordinate locks nobody else takes — refuse it up front.
            expected = Path(expected_install_root)
            if not expected.is_absolute() or expected.is_symlink() or not expected.is_dir():
                raise AdmissionError(
                    "expected install root must be an existing absolute "
                    f"non-symlink directory: {expected}"
                )
            if self._root.resolve() != expected.resolve():
                raise AdmissionError(
                    "gate root does not match installer root "
                    f"({self._root.resolve()} != {expected.resolve()}); "
                    "admission would coordinate locks nobody else takes"
                )
        self._boot_id = boot_id
        self._root.mkdir(parents=True, exist_ok=True)
        self.state = OPEN
        self.recovered_closed = False
        self._controller_pid = 0
        with self._locked():
            if not (self._root / _RECORD).exists():
                self._save_record(
                    {"state": OPEN, "controller_id": "", "generation": 0, "maintenance_done": False}
                )
            else:
                # Resume the durable state as-is. A participant joining
                # during a live CLOSING must see CLOSING (admissions
                # denied), not a spurious REVIEW; a restarted controller
                # likewise resumes CLOSING and must drive it forward or
                # explicitly enter_review. recovered_closed is advisory.
                payload, _parts, _active = self._current_locked()
                self.recovered_closed = payload["state"] != OPEN

    # -- locking / persistence helpers (call only under _locked) -----------

    @contextmanager
    def _locked(self) -> Iterator[None]:
        self._root.mkdir(parents=True, exist_ok=True)
        fd = os.open(self._root / _LOCK, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)

    def _load_record_locked(self) -> dict:
        payload = _read_json(self._root / _RECORD)
        if payload.get("format") != _FORMAT:
            raise StaleOrCorruptRecord("admission record has wrong format")
        checksum = payload.get("checksum")
        body = {k: v for k, v in payload.items() if k != "checksum"}
        if not isinstance(checksum, str) or _checksum(body) != checksum:
            raise StaleOrCorruptRecord("admission record checksum mismatch (torn or tampered)")
        if payload.get("boot_id") != self._boot_id:
            raise StaleOrCorruptRecord("admission record is from a different boot; refusing")
        if payload.get("state") not in (OPEN, CLOSING, EXCLUSION, REVIEW):
            raise StaleOrCorruptRecord(f"unknown admission state {payload.get('state')!r}")
        pid = payload.get("controller_pid")
        self._controller_pid = pid if isinstance(pid, int) else 0
        return payload

    def _save_record(self, state_fields: dict) -> None:
        payload = {
            "format": _FORMAT,
            "boot_id": self._boot_id,
            "written_at": time.time(),
            "controller_pid": self._controller_pid,
            **state_fields,
        }
        payload["checksum"] = _checksum(payload)
        _write_json_atomic(self._root / _RECORD, payload)

    def _load_participants_locked(self) -> set[str]:
        path = self._root / _PARTICIPANTS
        if not path.exists():
            return set()
        data = _read_json(path)
        names = data.get("participants")
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise StaleOrCorruptRecord("participants record malformed")
        return set(names)

    def _load_active_locked(self) -> dict:
        path = self._root / _ACTIVE
        if not path.exists():
            return {}
        data = _read_json(path)
        tokens = data.get("tokens")
        if not isinstance(tokens, dict):
            raise StaleOrCorruptRecord("active record malformed")
        return tokens

    def _save_active_locked(self, tokens: dict) -> None:
        _write_json_atomic(self._root / _ACTIVE, {"tokens": tokens})

    def _load_restart_tokens_locked(self) -> dict:
        path = self._root / _TOKENS
        if not path.exists():
            return {}
        data = _read_json(path)
        tokens = data.get("tokens")
        if not isinstance(tokens, dict):
            raise StaleOrCorruptRecord("restart token record malformed")
        return tokens

    def _save_restart_tokens_locked(self, tokens: dict) -> None:
        _write_json_atomic(self._root / _TOKENS, {"tokens": tokens})

    def _current_locked(self) -> tuple[dict, set[str], dict]:
        """Load fresh shared state as-is (no recovery conversion here:
        that happens once at construction, otherwise a live CLOSING
        gate would spuriously flip to REVIEW on the next operation)."""
        payload = self._load_record_locked()
        self.state = payload["state"]
        return payload, self._load_participants_locked(), self._load_active_locked()

    @staticmethod
    def _require_controller(payload: dict, controller_id: str) -> None:
        if not payload.get("controller_id") or controller_id != payload["controller_id"]:
            raise WrongController("caller is not the claimed controller")

    # -- participant side ----------------------------------------------------

    def register_participant(self, participant_id: str) -> None:
        with self._locked():
            self._load_record_locked()
            participants = self._load_participants_locked()
            participants.add(participant_id)
            _write_json_atomic(self._root / _PARTICIPANTS, {"participants": sorted(participants)})

    def admit(self, participant_id: str) -> str:
        with self._locked():
            payload, participants, active = self._current_locked()
            if participant_id not in participants:
                raise NotEnrolled(f"participant {participant_id!r} is not enrolled")
            if payload["state"] != OPEN:
                raise AdmissionClosed(f"gate is {payload['state']}; new admissions denied")
            token = secrets.token_hex(16)
            active[token] = {
                "participant": participant_id,
                "pid": os.getpid(),
                "boot_id": self._boot_id,
                "admitted_at": time.time(),
            }
            self._save_active_locked(active)
            return token

    def done(self, token: str) -> None:
        with self._locked():
            self._load_record_locked()
            active = self._load_active_locked()
            if token not in active:
                raise AdmissionError("unknown or already-released admission token")
            del active[token]
            self._save_active_locked(active)

    def active_count(self) -> int:
        with self._locked():
            self._load_record_locked()
            return len(self._load_active_locked())

    def refresh(self) -> str:
        """Reload shared state from disk and return the current state.

        ``self.state`` is a mirror updated by this instance's own
        operations; other processes may have moved the gate since, so
        callers must not trust the mirror across processes without
        refreshing (or performing an operation, which reloads).
        """
        with self._locked():
            payload, _parts, _active = self._current_locked()
            return payload["state"]

    # -- controller side -------------------------------------------------------

    def claim_controller(self, controller_id: str) -> None:
        """Claim controller ownership with this process's pid recorded.

        Takeover rules: an unclaimed gate, the same controller id, or a
        *dead* previous controller while the gate is OPEN may claim.
        A dead controller mid-close (non-OPEN) must go through
        ``recover_controller`` (which lands in REVIEW), and a live
        duplicate controller process is always refused.
        """
        with self._locked():
            payload = self._load_record_locked()
            owner = payload.get("controller_id") or ""
            owner_pid = self._controller_pid
            if owner and owner_pid and owner_pid != os.getpid() and _pid_alive(owner_pid):
                raise WrongController(f"controller already claimed by live {owner!r}")
            if owner and owner != controller_id:
                if payload["state"] != OPEN:
                    raise WrongController(
                        f"controller already claimed by {owner!r}; "
                        "use recover_controller after verifying it stopped"
                    )
                if owner_pid and _pid_alive(owner_pid):
                    raise WrongController(f"controller already claimed by live {owner!r}")
            self._controller_pid = os.getpid()
            self._save_record(
                {k: payload[k] for k in ("state", "generation", "maintenance_done") if k in payload}
                | {
                    "controller_id": controller_id,
                    "generation": payload.get("generation", 0),
                    "maintenance_done": bool(payload.get("maintenance_done")),
                }
            )

    def recover_controller(self, controller_id: str) -> None:
        """Recover ownership after the recorded controller process died.

        Refused while the recorded controller pid is alive. On success
        the gate lands in REVIEW (fail closed) unless it was OPEN, the
        caller becomes controller with its own pid recorded, and no
        admission is reopened implicitly.
        """
        with self._locked():
            payload = self._load_record_locked()
            owner_pid = self._controller_pid
            if owner_pid and owner_pid != os.getpid() and _pid_alive(owner_pid):
                raise WrongController("recorded controller is still alive; recovery refused")
            was_state = payload["state"]
            new_state = REVIEW if was_state != OPEN else OPEN
            self._controller_pid = os.getpid()
            self._save_record(
                {
                    "state": new_state,
                    "controller_id": controller_id,
                    "generation": payload.get("generation", 0),
                    "maintenance_done": False,
                }
            )
            self.state = new_state
            self.recovered_closed = was_state != OPEN

    def begin_close(self, controller_id: str) -> None:
        with self._locked():
            payload, _parts, _active = self._current_locked()
            self._require_controller(payload, controller_id)
            if payload["state"] != OPEN:
                raise AdmissionError(f"cannot begin close from state {payload['state']}")
            self._save_record(
                {
                    "state": CLOSING,
                    "controller_id": controller_id,
                    "generation": payload.get("generation", 0),
                    "maintenance_done": False,
                }
            )
            self.state = CLOSING

    def acquire_exclusion(self, controller_id: str) -> bool:
        with self._locked():
            payload, _parts, active = self._current_locked()
            self._require_controller(payload, controller_id)
            if payload["state"] != CLOSING:
                raise AdmissionError(f"exclusion requires CLOSING state, got {payload['state']}")
            if active:
                return False
            self._save_record(
                {
                    "state": EXCLUSION,
                    "controller_id": controller_id,
                    "generation": payload.get("generation", 0),
                    "maintenance_done": False,
                }
            )
            self.state = EXCLUSION
            return True

    @contextmanager
    def maintenance_exclusion(self, controller_id: str) -> Iterator[None]:
        """Hold real install + writer locks under the admission exclusion.

        Lock ordering (the only supported order): the admission flock
        is held across the state check *and* both lock acquisitions, so
        no other process can change gate state in between; it is then
        released before the maintenance body runs (admissions are
        denied by state, not by blocking on the flock, and the real
        flocks are what protect the work). Order: admission (check +
        acquire only) → install (``release_switch._install_lock``,
        nonblocking) → writer maintenance lease (exclusive,
        nonblocking); on exit they release in reverse order. Busy
        install lock raises ``OSError`` before the writer lease is
        touched; busy writer lease raises ``WriterGateBusy`` and
        unwinds the install lock. Re-entry is not supported: nested
        acquisition raises ``OSError`` from the nonblocking install
        flock and leaves the outer hold intact. The gate remains in
        EXCLUSION state after the context; reopening is the separate
        ``verify_and_reopen`` step. Concurrent controller calls from
        this same process remain caller error.

        Production wiring must also reconcile roots: install/writer
        locks here use this gate's root, which must be the same root
        the installer and writer participants actually use.
        """
        stack = ExitStack()
        acquired = False
        try:
            with self._locked():
                payload = self._load_record_locked()
                self._require_controller(payload, controller_id)
                if payload["state"] != EXCLUSION:
                    raise AdmissionError(
                        f"maintenance exclusion requires EXCLUSION state, got {payload['state']}"
                    )
                stack.enter_context(release_switch._install_lock(self._root))
                stack.enter_context(writer_gate.maintenance_lease(self._root))
                acquired = True
        finally:
            if not acquired:
                stack.close()
        try:
            yield
        finally:
            stack.close()

    def complete_maintenance(self, controller_id: str) -> None:
        with self._locked():
            payload, _parts, _active = self._current_locked()
            self._require_controller(payload, controller_id)
            if payload["state"] != EXCLUSION:
                raise AdmissionError(
                    f"maintenance requires EXCLUSION state, got {payload['state']}"
                )
            self._save_record(
                {
                    "state": EXCLUSION,
                    "controller_id": controller_id,
                    "generation": payload.get("generation", 0),
                    "maintenance_done": True,
                }
            )

    def issue_restart_token(
        self, controller_id: str, service_id: str, *, ttl_s: float = 300
    ) -> str:
        """Issue a single-use restart token for one designated service.

        Requires EXCLUSION state with maintenance completed. Only the
        token's SHA-256 hash is persisted, bound to service, generation,
        boot, and expiry. The raw token is returned once for delivery
        to the restarting service through whatever protected channel
        production wiring provides (not modeled here).
        """
        if ttl_s <= 0:
            raise ValueError("restart token ttl must be positive")
        with self._locked():
            payload, _parts, _active = self._current_locked()
            self._require_controller(payload, controller_id)
            if payload["state"] != EXCLUSION:
                raise AdmissionError(
                    f"restart tokens require EXCLUSION state, got {payload['state']}"
                )
            if not payload.get("maintenance_done"):
                raise AdmissionError("maintenance has not been completed under exclusion")
            token = secrets.token_hex(32)
            now = time.time()
            tokens = self._load_restart_tokens_locked()
            tokens[_token_hash(token)] = {
                "service": service_id,
                "generation": payload.get("generation", 0),
                "boot_id": self._boot_id,
                "controller_id": controller_id,
                "issued_at": now,
                "expires_at": now + float(ttl_s),
                "status": "issued",
                "consumed_pid": None,
            }
            self._save_restart_tokens_locked(tokens)
            return token

    def consume_restart_token(self, service_id: str, token: str) -> bool:
        """Redeem a restart token at service startup (single-use)."""
        with self._locked():
            self._load_record_locked()
            tokens = self._load_restart_tokens_locked()
            entry = tokens.get(_token_hash(token))
            if not isinstance(entry, dict):
                raise AdmissionError("unknown restart token")
            if entry.get("service") != service_id:
                raise AdmissionError("restart token service mismatch")
            if entry.get("boot_id") != self._boot_id:
                raise AdmissionError("restart token boot mismatch")
            if entry.get("status") != "issued":
                raise AdmissionError(f"restart token already {entry.get('status')}")
            if time.time() > float(entry.get("expires_at", 0)):
                raise AdmissionError("restart token expired")
            entry["status"] = "consumed"
            entry["consumed_pid"] = os.getpid()
            entry["consumed_at"] = time.time()
            self._save_restart_tokens_locked(tokens)
            return True

    def revoke_restart_token(self, controller_id: str, token: str) -> None:
        """Controller-only revocation of an unconsumed restart token."""
        with self._locked():
            payload, _parts, _active = self._current_locked()
            self._require_controller(payload, controller_id)
            tokens = self._load_restart_tokens_locked()
            entry = tokens.get(_token_hash(token))
            if not isinstance(entry, dict):
                raise AdmissionError("unknown restart token")
            if entry.get("status") != "issued":
                raise AdmissionError(f"restart token already {entry.get('status')}")
            entry["status"] = "revoked"
            self._save_restart_tokens_locked(tokens)

    def verify_and_reopen(self, controller_id: str, *, verified: bool) -> None:
        with self._locked():
            payload, _parts, active = self._current_locked()
            self._require_controller(payload, controller_id)
            if not verified:
                raise AdmissionError("reopen requires a verification signal")
            if active:
                raise AdmissionError("cannot reopen with active participants")
            if payload["state"] == EXCLUSION and not payload.get("maintenance_done"):
                raise AdmissionError("maintenance has not been completed under exclusion")
            outstanding = sum(
                1
                for e in self._load_restart_tokens_locked().values()
                if isinstance(e, dict) and e.get("status") == "issued"
            )
            if outstanding:
                raise AdmissionError(
                    f"restart tokens outstanding: {outstanding} unconsumed/unrevoked"
                )
            if payload["state"] not in (EXCLUSION, REVIEW):
                raise AdmissionError(f"cannot reopen from state {payload['state']}")
            self._save_record(
                {
                    "state": OPEN,
                    "controller_id": controller_id,
                    "generation": int(payload.get("generation", 0)) + 1,
                    "maintenance_done": False,
                }
            )
            self.state = OPEN
            self.recovered_closed = False

    def enter_review(self, controller_id: str) -> None:
        with self._locked():
            payload, _parts, _active = self._current_locked()
            self._require_controller(payload, controller_id)
            self._save_record(
                {
                    "state": REVIEW,
                    "controller_id": controller_id,
                    "generation": payload.get("generation", 0),
                    "maintenance_done": False,
                }
            )
            self.state = REVIEW

    def prune_stale(self, controller_id: str) -> int:
        """Remove tokens whose holder pid is dead (or from another boot).

        Controller-authorized manual recovery only; PID reuse caveat in
        the module docstring applies.
        """
        with self._locked():
            payload, _parts, active = self._current_locked()
            self._require_controller(payload, controller_id)
            stale = []
            for token, entry in active.items():
                if not isinstance(entry, dict) or entry.get("boot_id") != self._boot_id:
                    stale.append(token)
                elif not _pid_alive(entry.get("pid")):
                    stale.append(token)
            for token in stale:
                del active[token]
            if stale:
                self._save_active_locked(active)
            return len(stale)


__all__ = [
    "AdmissionClosed",
    "AdmissionError",
    "NotEnrolled",
    "SharedAdmissionGate",
    "StaleOrCorruptRecord",
    "WrongController",
]
