"""BD-1 pre-import admission enrollment (config.py hook helper).

When ``CELINA_ADMISSION_ENROLL=1`` (and ``DRY_RUN != 1``), ``config.py``
calls :func:`enroll_from_config` during import so this process registers
with the shared admission gate for every effective storage root
(``SHARED_STORAGE_DIR`` plus the parents of ``DB_PATH``/``CACHE_DB_PATH``)
and holds an admission token for its lifetime. A controller can therefore
see the participant in ``participants.json``/``active.json`` and cannot
take exclusion until the token is released (normal exit via ``atexit``,
explicit :meth:`AdmissionEnrollment.release`, or a controller-authorized
``prune_stale`` for crashed holders).

Failure policy is fail-closed: any gate error raises
:class:`AdmissionEnrollmentError`, aborting the importing process before
any writer runs. A silently unenrolled writer that believes itself
protected is worse than a loud refusal.

Limitations (inherited from ``admission_gate_xproc``): only cooperating
processes using this gate and the same root/boot participate; a killed
holder's token leaks until ``prune_stale``; ``refresh()`` only mirrors
durable state (tokens do not expire, so no background refresh thread is
spawned); enrollment does not by itself block SQLite opens — it makes
the participant visible/drainable to the controller and keeps the real
install/writer flocks as the enforcement layer under exclusion.

The gate class is imported lazily inside :func:`enroll_from_config` so
importing this module (or ``config.py`` with enrollment disabled) does
not pull the flock-based gate subtree into the process.
"""

from __future__ import annotations

import atexit
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

_BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")


class AdmissionEnrollmentError(RuntimeError):
    """Enrollment was requested but could not be completed (fail closed)."""


def _read_boot_id() -> str:
    try:
        boot_id = _BOOT_ID_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown-boot"
    return boot_id or "unknown-boot"


def _parent_of(value: Any) -> Path | None:
    if value is None:
        return None
    return Path(value).parent


def _effective_roots(config_module: ModuleType) -> tuple[Path, ...]:
    candidates = (
        getattr(config_module, "SHARED_STORAGE_DIR", None),
        _parent_of(getattr(config_module, "DB_PATH", None)),
        _parent_of(getattr(config_module, "CACHE_DB_PATH", None)),
    )
    roots: list[Path] = []
    for candidate in candidates:
        if candidate is None:
            continue
        path = Path(candidate)
        if path not in roots:
            roots.append(path)
    if not roots:
        raise AdmissionEnrollmentError(
            "config exposes no storage root (SHARED_STORAGE_DIR/DB_PATH/CACHE_DB_PATH)"
        )
    return tuple(roots)


@dataclass
class AdmissionEnrollment:
    """One process's admission enrollment across its effective roots."""

    participant_id: str
    boot_id: str
    roots: tuple[Path, ...]
    _gates: tuple[Any, ...]
    _tokens: tuple[str, ...]
    _released: bool = field(default=False, repr=False)

    @property
    def gates(self) -> tuple[Any, ...]:
        return self._gates

    @property
    def tokens(self) -> tuple[str, ...]:
        return self._tokens

    def refresh_states(self) -> dict[Path, str]:
        """Return the durable gate state per root (no token renewal)."""
        return {
            root: gate.refresh() for root, gate in zip(self.roots, self._gates, strict=True)
        }

    def release(self) -> None:
        """Best-effort token release; idempotent and never raises."""
        if self._released:
            return
        self._released = True
        for gate, token in zip(reversed(self._gates), reversed(self._tokens), strict=True):
            try:
                gate.done(token)
            except Exception:  # noqa: BLE001 - atexit path must never raise
                pass


def _rollback(gates: list[Any], tokens: list[str]) -> None:
    for gate, token in zip(reversed(gates), reversed(tokens), strict=True):
        try:
            gate.done(token)
        except Exception:  # noqa: BLE001 - rollback is best-effort
            pass


def enroll_from_config(config_module: ModuleType) -> AdmissionEnrollment:
    """Enroll this process in the admission gate for the config roots.

    Registers one participant id (pid:boot_id:nonce — pid alone is unsafe
    under pid reuse) per effective root, then admits it to obtain a
    lifetime token per root. Any failure rolls back partial enrollments
    and raises :class:`AdmissionEnrollmentError` (fail closed).
    """
    try:
        from .admission_gate_xproc import SharedAdmissionGate
    except Exception as exc:  # noqa: BLE001 - unavailable gate must fail closed
        raise AdmissionEnrollmentError(f"admission gate unavailable: {exc}") from exc

    roots: tuple[Path, ...] = ()
    boot_id = ""
    participant_id = ""
    gates: list[Any] = []
    tokens: list[str] = []
    try:
        roots = _effective_roots(config_module)
        boot_id = _read_boot_id()
        participant_id = f"{os.getpid()}:{boot_id}:{secrets.token_hex(8)}"
        for root in roots:
            gate = SharedAdmissionGate(root, boot_id=boot_id)
            gate.register_participant(participant_id)
            token = gate.admit(participant_id)
            gates.append(gate)
            tokens.append(token)
    except AdmissionEnrollmentError:
        _rollback(gates, tokens)
        raise
    except Exception as exc:  # noqa: BLE001 - fail closed at import by design
        _rollback(gates, tokens)
        root_names = [str(r) for r in roots] or ["<unknown>"]
        raise AdmissionEnrollmentError(
            f"admission enrollment failed for root(s) {root_names}: {exc}"
        ) from exc

    enrollment = AdmissionEnrollment(
        participant_id=participant_id,
        boot_id=boot_id,
        roots=roots,
        _gates=tuple(gates),
        _tokens=tuple(tokens),
    )
    atexit.register(enrollment.release)
    return enrollment


__all__ = [
    "AdmissionEnrollment",
    "AdmissionEnrollmentError",
    "enroll_from_config",
]
