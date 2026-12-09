"""EXPERIMENTAL admission-gate prototype — not wired into any runtime path.

Implements the state machine sketched in
``docs/PHASE1_ADMISSION_PROTOCOL_DESIGN.md`` for a single process:
enrolled participants must be admitted before work, closing admission
denies new work immediately, already-admitted work must drain before a
(fictional) exclusion can be taken, maintenance completes under
exclusion, and reopening requires an explicit verification caller
signal. A JSON record file persists the gate label across restarts.

Explicit limitations (do not mistake this for a barrier):
- The lock is process-local. There is **no cross-process atomicity**:
  two processes constructing controllers for the same record will diverge.
  A real protocol needs a flock-guarded shared-state handshake.
- "Exclusion" here is a state label, not the real install/writer flocks.
- ``verified=True`` is a caller-supplied oracle flag, not a health or
  data-compatibility check.
- The record checksum detects torn/tampered writes, not rollback to an
  older valid record on the same boot (see the crash-persistence
  counterexamples in ``PHASE1_ADMISSION_ENROLLMENT_CRASH.md``).
  Different-boot OPEN records are refused; non-OPEN records recover as
  REVIEW (fail closed), never auto-open.
- Directory fsync is best-effort (unsupported on some platforms).

Nothing in production imports this module. It exists so the protocol
state machine can be exercised by tests before any integration design
is proposed for approval.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from pathlib import Path

OPEN = "open"
CLOSING = "closing"
EXCLUSION = "exclusion"
REVIEW = "review"

_FORMAT = "celina.admission.prototype.v1"


class AdmissionError(RuntimeError):
    """Base refusal for prototype admission operations."""


class NotEnrolled(AdmissionError):
    """Participant id was never enrolled with this gate."""


class AdmissionClosed(AdmissionError):
    """Gate is not OPEN; new admissions are denied."""


class WrongController(AdmissionError):
    """Caller is not the single claimed controller (or none claimed)."""


class StaleOrCorruptRecord(AdmissionError):
    """Persisted record is torn, tampered, or from another boot."""


def _checksum(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(canonical).hexdigest()


class AdmissionController:
    """Single-process admission state machine with a durable label record."""

    def __init__(self, record_path: Path, *, boot_id: str) -> None:
        self._record_path = Path(record_path)
        self._boot_id = boot_id
        self._lock = threading.Lock()
        self._enrolled: set[str] = set()
        self._active: dict[str, str] = {}
        self._controller_id: str | None = None
        self._generation = 0
        self._maintenance_done = False
        self.recovered_closed = False
        self.state = OPEN
        self._record_path.parent.mkdir(parents=True, exist_ok=True)
        if self._record_path.exists():
            self._load_record()
        else:
            self._persist()

    # -- record handling -------------------------------------------------

    def _load_record(self) -> None:
        try:
            payload = json.loads(self._record_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise StaleOrCorruptRecord(f"unreadable admission record: {exc}") from exc
        if not isinstance(payload, dict) or payload.get("format") != _FORMAT:
            raise StaleOrCorruptRecord("admission record has wrong format")
        checksum = payload.get("checksum")
        body = {k: v for k, v in payload.items() if k != "checksum"}
        if not isinstance(checksum, str) or _checksum(body) != checksum:
            raise StaleOrCorruptRecord("admission record checksum mismatch (torn or tampered)")
        if payload.get("boot_id") != self._boot_id:
            raise StaleOrCorruptRecord("admission record is from a different boot; refusing")
        state = payload.get("state")
        if state not in (OPEN, CLOSING, EXCLUSION, REVIEW):
            raise StaleOrCorruptRecord(f"admission record has unknown state {state!r}")
        self._controller_id = payload.get("controller_id") or None
        generation = payload.get("generation")
        self._generation = generation if isinstance(generation, int) else 0
        if state == OPEN:
            self.state = OPEN
        else:
            # Fail closed: anything not OPEN at restart needs operator review.
            self.state = REVIEW
            self.recovered_closed = True

    def _persist(self) -> None:
        payload = {
            "format": _FORMAT,
            "state": self.state,
            "boot_id": self._boot_id,
            "controller_id": self._controller_id or "",
            "generation": self._generation,
            "written_at": time.time(),
        }
        payload["checksum"] = _checksum(payload)
        tmp = self._record_path.with_name(self._record_path.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()
            try:
                import os

                os.fsync(stream.fileno())
            except OSError:
                pass  # best-effort; see module limitations
        tmp.replace(self._record_path)

    # -- controller ownership ---------------------------------------------

    def claim_controller(self, controller_id: str) -> None:
        with self._lock:
            if self._controller_id is not None and self._controller_id != controller_id:
                raise WrongController(
                    f"controller already claimed by {self._controller_id!r}"
                )
            self._controller_id = controller_id
            self._persist()

    def _require_controller(self, controller_id: str) -> None:
        if self._controller_id is None or controller_id != self._controller_id:
            raise WrongController("caller is not the claimed controller")

    # -- participant side ---------------------------------------------------

    def enroll(self, participant_id: str) -> None:
        with self._lock:
            self._enrolled.add(participant_id)

    def admit(self, participant_id: str) -> str:
        with self._lock:
            if participant_id not in self._enrolled:
                raise NotEnrolled(f"participant {participant_id!r} is not enrolled")
            if self.state != OPEN:
                raise AdmissionClosed(f"gate is {self.state}; new admissions denied")
            token = secrets.token_hex(16)
            self._active[token] = participant_id
            return token

    def done(self, token: str) -> None:
        with self._lock:
            if token not in self._active:
                raise AdmissionError("unknown or already-released admission token")
            del self._active[token]

    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    # -- controller side ------------------------------------------------------

    def begin_close(self, controller_id: str) -> None:
        with self._lock:
            self._require_controller(controller_id)
            if self.state != OPEN:
                raise AdmissionError(f"cannot begin close from state {self.state}")
            self.state = CLOSING
            self._persist()

    def acquire_exclusion(self, controller_id: str) -> bool:
        """Represent fictional install+writer exclusion once fully drained."""
        with self._lock:
            self._require_controller(controller_id)
            if self.state != CLOSING:
                raise AdmissionError(f"exclusion requires CLOSING state, got {self.state}")
            if self._active:
                return False
            self.state = EXCLUSION
            self._persist()
            return True

    def complete_maintenance(self, controller_id: str) -> None:
        with self._lock:
            self._require_controller(controller_id)
            if self.state != EXCLUSION:
                raise AdmissionError(f"maintenance requires EXCLUSION state, got {self.state}")
            self._maintenance_done = True

    def verify_and_reopen(self, controller_id: str, *, verified: bool) -> None:
        with self._lock:
            self._require_controller(controller_id)
            if not verified:
                raise AdmissionError("reopen requires a verification signal")
            if self._active:
                raise AdmissionError("cannot reopen with active participants")
            if self.state == EXCLUSION and not self._maintenance_done:
                raise AdmissionError("maintenance has not been completed under exclusion")
            if self.state not in (EXCLUSION, REVIEW):
                raise AdmissionError(f"cannot reopen from state {self.state}")
            self.state = OPEN
            self._maintenance_done = False
            self._generation += 1
            self.recovered_closed = False
            self._persist()

    def enter_review(self, controller_id: str, reason: str) -> None:
        with self._lock:
            self._require_controller(controller_id)
            self.state = REVIEW
            self._maintenance_done = False
            self._persist()


__all__ = [
    "AdmissionClosed",
    "AdmissionController",
    "AdmissionError",
    "CLOSING",
    "EXCLUSION",
    "NotEnrolled",
    "OPEN",
    "REVIEW",
    "StaleOrCorruptRecord",
    "WrongController",
]
