"""Gear 0.5 — always-hot short-task worker.

The layer between "no model at all" (Gear 0 reflex + caches) and "spin up a
real LLM" (Gear 1). It handles the four shapes that are pure waste on a
larger model: ``single_tool``, ``short_gen``, ``extract``, ``translate_short``.

Design commitments
------------------
1. **Model-file-driven.** ``execute_short`` picks Qwen3.5-0.8B,
   BotPsy-0.8B, SmolLM2-135M or LFM2.5-1.2B from what is on disk. Nothing
   here branches on a build flag, so a host that has the files uses them.
2. **Never invent an answer.** If no worker can serve the request, the
   result is ``Response(text="", error="model_unavailable",
   resolved_at="L3_failed")``. An empty answer with a reason is debuggable;
   a made-up sentence is not.
3. **Escalation is not implemented here.** ``execute_short`` returns a
   ``Response`` and the router decides what happens next — Agent 4 owns that
   decision, and the literal marker below is where it goes.

Interface Agent 4 relies on
---------------------------
    Response(text, resolved_at, emotion=None, error=None, metadata={})
    execute_short(user_input, route_result) -> Response
    cleanup(text) -> str
    retry_reasoning(user_input, context) -> Response
"""

from __future__ import annotations

import errno
import importlib.util
import json
import logging
import os
import re
import socket
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[4]
# Share Gear 0's explicit override; leave the existing default unchanged.
MODELS_DIR = Path(os.environ.get("CELINA_MODELS_DIR", _REPO_ROOT / "models"))

# Task shapes Gear 0.5 owns. Anything else belongs to a heavier gear.
GEAR05_TASK_SHAPES = frozenset({"single_tool", "short_gen", "extract", "translate_short"})

# Below this the router should not trust Gear 0's shape guess.
CONFIDENCE_THRESHOLD = 0.80

# The marker Agent 4 replaces. Kept as a module constant so a test can assert
# the decision point still exists at the correct seam.
ESCALATION_MARKER = "# Agent 4 will handle escalation here"

# ---------------------------------------------------------------------------
# Model manifest — filename -> what the worker is for
# ---------------------------------------------------------------------------

WORKER_MODELS: dict[str, dict[str, Any]] = {
    "qwen3.5-0.8b-q5_k_m.gguf": {
        "role": "general",
        "shapes": {"short_gen", "extract", "translate_short"},
        "ctx": 8192,
        # Forwarded to the server as a hint; Gear 0.5 still always terminates
        # the owned per-request process after the answer (see _llama_generate).
        "keep_alive": 0,
    },
    "botpsy-0.8b-q4_k_m.gguf": {
        "role": "tools",
        "shapes": {"single_tool"},
        "ctx": 4096,
        "keep_alive": 0,
    },
    "smollm2-135m-q4_k_m.gguf": {
        "role": "cleanup",
        "shapes": {"short_gen"},
        "ctx": 2048,
        "keep_alive": 0,
    },
    "lfm2.5-1.2b-thinking-q4_k_m.gguf": {
        "role": "reasoning",
        "shapes": set(),  # on demand only, never auto-selected
        "ctx": 4096,
        "keep_alive": 0,  # unload immediately: ~1 GB is not worth holding
    },
}

# Conservative admission floor for an owned worker spawn. This is a policy
# reserve, NOT a model-size estimate: it is deliberately not derived from the
# GGUF file size (weights are mmap'd and KV cache grows with context). Revisit
# after measuring per-worker RSS; 512 MiB is roughly 2x the llama-server PSS
# (164 MiB) recorded in the Phase 1 G08 evidence.
WORKER_MIN_FREE_MB = 512

# Concurrent spawn reservations: checking headroom and reserving it must be a
# single atomic step, otherwise two workers can both pass the check and
# together overcommit the same free memory. Each in-flight spawn reserves one
# floor; the reservation is released on every path out of _llama_generate.
_WORKER_RESERVATIONS = 0
_WORKER_RESERVATION_LOCK = threading.Lock()


def _reserve_worker_slot() -> None:
    """Atomically reserve one worker floor against current cgroup-aware headroom."""
    global _WORKER_RESERVATIONS
    from .resource_headroom import effective_available_mb

    with _WORKER_RESERVATION_LOCK:
        free_mb = effective_available_mb()
        needed_mb = WORKER_MIN_FREE_MB * (_WORKER_RESERVATIONS + 1)
        if free_mb < needed_mb:
            raise RuntimeError(
                f"insufficient memory headroom: {free_mb} MiB available, "
                f"{needed_mb} MiB needed for {_WORKER_RESERVATIONS + 1} concurrent "
                "worker(s) (cgroup-aware estimate; not a model-size claim)"
            )
        _WORKER_RESERVATIONS += 1


def _release_worker_slot() -> None:
    global _WORKER_RESERVATIONS
    with _WORKER_RESERVATION_LOCK:
        _WORKER_RESERVATIONS = max(0, _WORKER_RESERVATIONS - 1)


def _have_module(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


# ---------------------------------------------------------------------------
# Response contract
# ---------------------------------------------------------------------------


@dataclass
class Response:
    """Gear 0.5's answer, or the reason there is none.

    ``resolved_at`` uses Agent 1's telemetry vocabulary plus two Gear 0.5
    values: ``L0.5`` for a worker answer and ``L3_failed`` for "we could not
    answer and must not pretend otherwise".
    """

    text: str
    resolved_at: str
    emotion: str | None = None
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def ok(self) -> bool:
        return self.error is None and bool(self.text)


class CleanupUnconfirmed(RuntimeError):
    """The owned worker process could not be confirmed stopped.

    Raised instead of returning an answer: a possibly-resident worker must
    block any competing model load, so callers translate this into a
    ``cleanup_uncertain`` / ``can_retry_main_brain=False`` failure and discard
    any text produced before the failed cleanup.
    """


def _unavailable(reason: str, shape: str) -> Response:
    """The only permitted failure shape: empty text plus a machine reason."""
    logger.warning("gear05 unavailable (%s) for shape=%s", reason, shape)
    return Response(
        text="",
        resolved_at="L3_failed",
        error="model_unavailable",
        metadata={"reason": reason},
    )


def _cleanup_blocked(
    reason: str, shape: str, *, worker: str | None = None, model: str | None = None
) -> Response:
    """Failure shape for unconfirmed cleanup: no text, retry explicitly blocked."""
    logger.warning("gear05 cleanup unconfirmed (%s) for shape=%s", reason, shape)
    metadata: dict[str, Any] = {
        "reason": reason,
        "cleanup_uncertain": True,
        "can_retry_main_brain": False,
    }
    if worker is not None:
        metadata["worker"] = worker
    if model is not None:
        metadata["model"] = model
    return Response(
        text="",
        resolved_at="L3_failed",
        error="model_unavailable",
        metadata=metadata,
    )


# Cleanup latch: once cleanup for a model path is unconfirmed, later
# requests for that model fail closed -- without starting a server --
# until an operator verifies the worker actually stopped and clears the
# latch. The latch lives in memory AND in a small persistent record file
# (gear05_latch.json), so it survives restart and a separate operator
# CLI process (``python -m celina_pkg gear05-latch``) sees and clears the
# same set the daemon enforces: every check re-reads the file, so an
# operator recovery takes effect without a daemon restart. A corrupt or
# unreadable latch file fails CLOSED (sentinel blocks every model) until
# an operator inspects it and runs ``reset-corrupt``. Persistence is
# best-effort: if the write fails, the in-process latch still protects
# this process. (Previously restart alone cleared the latch, relying on
# the next load() port check as backstop; persistence is strictly more
# fail-closed.)
_CLEANUP_UNCERTAIN: set[str] = set()
_CLEANUP_LATCH_LOCK = threading.Lock()

_LATCH_FILE_VERSION = 1
_LATCH_CORRUPT_SENTINEL = "*"


def _latch_file() -> Path:
    """Resolve at call time so tests/CLI can redirect via environment."""
    override = os.environ.get("CELINA_GEAR05_LATCH_FILE")
    if override:
        return Path(override)
    root = Path(os.environ.get("CELINA_STORAGE_DIR", Path.home() / ".celina" / "storage"))
    return root / "gear05_latch.json"


def _read_persistent_latch() -> tuple[set[str], bool]:
    """Return (latched model paths, corrupt). Absent file is clean-empty;
    an unreadable/malformed file is corrupt and yields the sentinel."""
    path = _latch_file()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return set(), False
    except OSError:
        logger.warning("gear05: latch file %s unreadable; failing closed", path, exc_info=True)
        return {_LATCH_CORRUPT_SENTINEL}, True
    try:
        data = json.loads(text)
        if not isinstance(data, dict) or data.get("version") != _LATCH_FILE_VERSION:
            raise ValueError("latch file version/shape mismatch")
        latched = data.get("latched")
        if not isinstance(latched, dict):
            raise ValueError("latch file 'latched' must be an object")
        return {str(name) for name in latched}, False
    except (ValueError, TypeError):
        logger.warning("gear05: latch file %s corrupt; failing closed", path, exc_info=True)
        return {_LATCH_CORRUPT_SENTINEL}, True


def _write_persistent_latch(models: set[str]) -> None:
    """Atomically replace the latch file (empty set deletes it).

    Best-effort: failures are logged, never raised -- the in-process
    latch still protects this process. Mirrors gear0_storage's atomic
    backend-state write (mkstemp + fsync + os.replace)."""
    path = _latch_file()
    try:
        if not models:
            path.unlink(missing_ok=True)
            return
        payload = json.dumps(
            {
                "version": _LATCH_FILE_VERSION,
                "latched": {
                    name: {"latched_at": time.time(), "reason": "cleanup_unconfirmed"}
                    for name in sorted(models)
                },
            },
            indent=2,
            sort_keys=True,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        temp_path = Path(name)
        published = False
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                fd = -1  # the file object owns the descriptor now
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, path)
            published = True
        finally:
            if not published:
                if fd >= 0:
                    os.close(fd)
                temp_path.unlink(missing_ok=True)
    except OSError:
        logger.warning("gear05: could not persist latch to %s", path, exc_info=True)


def _latch_key(model_path: Path) -> str:
    return str(model_path)


def _is_latched(model_path: Path) -> bool:
    with _CLEANUP_LATCH_LOCK:
        if _latch_key(model_path) in _CLEANUP_UNCERTAIN:
            return True
    persistent, corrupt = _read_persistent_latch()
    return corrupt or _latch_key(model_path) in persistent


def _latch_cleanup_uncertain(model_path: Path) -> None:
    with _CLEANUP_LATCH_LOCK:
        _CLEANUP_UNCERTAIN.add(_latch_key(model_path))
        memory = set(_CLEANUP_UNCERTAIN)
    persistent, corrupt = _read_persistent_latch()
    if corrupt:
        # Preserve the corrupt file for operator inspection; the
        # in-process latch above still blocks this model here.
        logger.warning("gear05: latch file corrupt; new latch kept in memory only")
        return
    _write_persistent_latch(persistent | memory)


def cleanup_uncertain_models() -> list[str]:
    """Model paths whose worker cleanup is latched unconfirmed.

    Union of the in-process latch and the persistent record. A corrupt
    latch file contributes the "*" sentinel (unknown models, blocked).
    """
    with _CLEANUP_LATCH_LOCK:
        memory = set(_CLEANUP_UNCERTAIN)
    persistent, _corrupt = _read_persistent_latch()
    return sorted(memory | persistent)


def latch_file_status() -> dict:
    """Diagnostics for the persistent latch record (CLI + router status)."""
    with _CLEANUP_LATCH_LOCK:
        memory = set(_CLEANUP_UNCERTAIN)
    persistent, corrupt = _read_persistent_latch()
    return {
        "file": str(_latch_file()),
        "corrupt": corrupt,
        "persistent_models": sorted(persistent),
        "memory_models": sorted(memory),
        "latched_models": sorted(memory | persistent),
    }


def verify_latched_worker_stopped(
    model_path: Path, *, host: str = "127.0.0.1", port: int = 8081, timeout: float = 0.5
) -> dict:
    """Operator check: is anything still listening on the worker port?

    ``stopped`` is True only on an explicit connection-refused, or —
    on loopback only — after repeated connect timeouts (some stacks,
    notably Windows, drop SYNs to closed loopback ports instead of
    refusing; a listening socket always completes a loopback handshake
    promptly, so persistent timeout is positive silence evidence
    there). A successful connect, or a non-loopback timeout (which may
    mean filtered), is not-stopped: fail-closed. This proves port
    silence only — it cannot prove the latched model's process
    identity (see lifecycle findings); the operator must still confirm
    which worker they stopped.
    """
    import ipaddress

    try:
        is_loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        is_loopback = False
    port_free = False
    timed_out = False
    for _attempt in range(3):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                pass
            port_free = False
            timed_out = False
            break
        except ConnectionRefusedError:
            port_free = True
            break
        except TimeoutError:
            timed_out = True
        except OSError as exc:
            if exc.errno == errno.ECONNREFUSED:
                port_free = True
                break
            timed_out = isinstance(exc, TimeoutError)
    if not port_free and timed_out and is_loopback:
        port_free = True
    return {
        "model": str(model_path),
        "host": host,
        "port": port,
        "port_free": port_free,
        "stopped": port_free,
    }


def recover_latched_worker(
    model_path: Path, *, verified_stopped: bool = False, host: str = "127.0.0.1", port: int = 8081
) -> dict:
    """Clear one model's latch after operator-verified shutdown.

    Requires the explicit ``verified_stopped=True`` operator assertion
    *and* a fresh port-silence check; either failing leaves the latch
    in place. This is the documented operator procedure step (see
    PHASE1_GEAR05_LIFECYCLE_FINDINGS.md); it never signals any process.
    """
    if not verified_stopped:
        raise RuntimeError(
            "operator must verify the worker stopped (verified_stopped=True) "
            "before clearing the latch"
        )
    path = Path(model_path)
    if not _is_latched(path):
        raise RuntimeError(f"model is not latched: {path}")
    check = verify_latched_worker_stopped(path, host=host, port=port)
    if not check["stopped"]:
        raise RuntimeError(
            f"worker port {port} still responding; refusing to clear "
            f"latch for {path.name} (stop the worker first)"
        )
    clear_cleanup_latch(path)
    return {"model": str(path), "cleared": True, "port_check": check}


def clear_cleanup_latch(model_path: Path | None = None) -> None:
    """Clear the cleanup latch for one model path (or all models if None).

    Operator action only: call this after verifying the worker process has
    actually stopped. This never signals or kills any process itself.
    Clears both the in-process latch and the persistent record. If the
    persistent record is corrupt it is left untouched for inspection
    (the sentinel keeps failing closed; see the ``reset-corrupt`` CLI).
    """
    with _CLEANUP_LATCH_LOCK:
        if model_path is None:
            _CLEANUP_UNCERTAIN.clear()
        else:
            _CLEANUP_UNCERTAIN.discard(_latch_key(model_path))
        memory = set(_CLEANUP_UNCERTAIN)
    persistent, corrupt = _read_persistent_latch()
    if corrupt:
        logger.warning("gear05: latch file corrupt; clear left it untouched for inspection")
        return
    remaining = set() if model_path is None else (persistent - {_latch_key(model_path)})
    _write_persistent_latch(remaining | memory)


# ---------------------------------------------------------------------------
# Operator CLI: python -m celina_pkg gear05-latch status|check|recover|reset-corrupt
#
# Operates on the persistent latch record, so it works from a separate
# process while the daemon keeps running (the daemon re-reads the file
# on every latch check). It never signals any process. There is
# deliberately NO raw "clear" subcommand: clearing requires the same
# verified-stopped assertion + fresh port-silence check as
# recover_latched_worker().
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """Gear 0.5 cleanup-latch operator CLI. Returns a process exit code."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="gear05-latch",
        description=(
            "Inspect/recover Gear 0.5 cleanup latches. Never signals any "
            "process; recover requires --verified-stopped plus a fresh "
            "port-silence check."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="print latch state as JSON (exit 0 clean, 1 latched, 2 corrupt)")
    check_p = sub.add_parser("check", help="port-silence check only; mutates nothing")
    check_p.add_argument("model", help="latched model path")
    check_p.add_argument("--host", default="127.0.0.1")
    check_p.add_argument("--port", type=int, default=8081)
    recover_p = sub.add_parser("recover", help="clear one latch after verified shutdown")
    recover_p.add_argument("model", help="latched model path")
    recover_p.add_argument(
        "--verified-stopped",
        action="store_true",
        help="assert you stopped the worker and confirmed its identity",
    )
    recover_p.add_argument("--host", default="127.0.0.1")
    recover_p.add_argument("--port", type=int, default=8081)
    reset_p = sub.add_parser(
        "reset-corrupt", help="quarantine a corrupt latch file (kept as .corrupt-* backup)"
    )
    reset_p.add_argument(
        "--verified-inspection",
        action="store_true",
        help="assert you inspected the corrupt latch file",
    )
    args = parser.parse_args(argv)

    if args.command == "status":
        status = latch_file_status()
        print(json.dumps(status, indent=2, sort_keys=True))
        if status["corrupt"]:
            return 2
        return 1 if status["latched_models"] else 0

    if args.command == "check":
        result = verify_latched_worker_stopped(Path(args.model), host=args.host, port=args.port)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["stopped"] else 1

    if args.command == "recover":
        if not args.verified_stopped:
            print(
                "refusing: pass --verified-stopped after stopping the worker "
                "yourself and confirming which worker you stopped",
                file=sys.stderr,
            )
            return 2
        try:
            result = recover_latched_worker(
                Path(args.model), verified_stopped=True, host=args.host, port=args.port
            )
        except RuntimeError as exc:
            print(f"refusing: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0

    if args.command == "reset-corrupt":
        if not args.verified_inspection:
            print(
                "refusing: pass --verified-inspection after inspecting the corrupt latch file",
                file=sys.stderr,
            )
            return 2
        _models, corrupt = _read_persistent_latch()
        path = _latch_file()
        if not corrupt:
            print(f"refusing: latch file is not corrupt ({path})", file=sys.stderr)
            return 1
        backup = path.with_name(f"{path.name}.corrupt-{int(time.time())}")
        path.replace(backup)
        print(json.dumps({"reset": True, "backup": str(backup)}, indent=2, sort_keys=True))
        return 0

    parser.error(f"unknown command {args.command!r}")  # unreachable: required=True
    return 2


# ---------------------------------------------------------------------------
# Step 2a: cleanup() — the normalization everything else depends on
# ---------------------------------------------------------------------------


def cleanup(text: str) -> str:
    """Collapse whitespace and tighten punctuation around commas.

    ``cleanup('  hello  ,   world  ')`` -> ``'hello, world'``

    Rules, deliberately few:
      * strip the ends;
      * collapse every run of whitespace to one space;
      * remove spaces before ``, . ; : ! ?`` and ensure exactly one space after
        a comma/semicolon when text follows;
      * drop a space after an opening bracket and before a closing one.
    """
    if not text:
        return ""
    out = re.sub(r"\s+", " ", text).strip()

    # " ," / " ." / " ;" / " :" / " !" / " ?" -> attached punctuation
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)

    # Exactly one space after a comma or semicolon when a word follows,
    # except inside a number ("1,000") where a space would corrupt it.
    out = re.sub(r"([,;])(?=([^\s\d]))", r"\1 ", out)

    # Brackets hug their contents.
    out = re.sub(r"([(\[])\s+", r"\1", out)
    out = re.sub(r"\s+([)\]])", r"\1", out)

    return out.strip()


# ---------------------------------------------------------------------------
# Step 2b: JSON mode — the thing short workers are most often asked for
# ---------------------------------------------------------------------------


def parse_json_mode(raw: str) -> dict[str, Any]:
    """Parse a model's JSON-mode reply, refusing to guess.

    Models wrap JSON in prose, fences, or trailing commentary. We strip a
    fence and take the outermost balanced ``{...}``; if what remains is not
    valid JSON we raise instead of repairing it, because a repaired object is
    a fabricated one.
    """
    if not raw or not raw.strip():
        raise ValueError("empty JSON-mode reply")

    text = raw.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    if fence:
        text = fence.group(1).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"no JSON object in reply: {text[:80]!r}")
    candidate = text[start : end + 1]
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in reply: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"JSON-mode reply was {type(parsed).__name__}, not object")
    return parsed


def validate_tool_call(payload: dict[str, Any]) -> tuple[bool, str]:
    """Check a `single_tool` payload against the live tool schema.

    Returns ``(ok, reason)``. Validates against ``tools.TOOL_SCHEMAS`` rather
    than a local copy so a renamed or removed tool fails here instead of
    failing at dispatch time in the router.
    """
    name = payload.get("name") or payload.get("tool")
    if not name:
        return False, "no tool name"

    try:
        from . import tools as celina_tools
    except Exception as exc:  # pragma: no cover - tools always importable
        return False, f"tool schema unavailable: {exc}"

    schema = None
    for entry in getattr(celina_tools, "TOOL_SCHEMAS", []):
        fn = entry.get("function", {}) if isinstance(entry, dict) else {}
        if fn.get("name") == name:
            schema = fn
            break
    if schema is None:
        return False, f"unknown tool {name!r}"

    args = payload.get("arguments", payload.get("args", {}))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            return False, "arguments are not valid JSON"
    if not isinstance(args, dict):
        return False, "arguments are not an object"

    params = schema.get("parameters", {}) or {}
    required = params.get("required", []) or []
    missing = [r for r in required if r not in args]
    if missing:
        return False, f"missing required argument(s): {', '.join(missing)}"

    # Key-presence, not truthiness: a tool that declares `"properties": {}`
    # takes no arguments at all, so any argument it receives is invented.
    if "properties" in params:
        properties = params.get("properties") or {}
        unknown = [k for k in args if k not in properties]
        if unknown:
            # Not fatal in JSON Schema terms, but for a 0.8B model an invented
            # argument is a strong sign the tool was misselected.
            return False, f"unknown argument(s): {', '.join(unknown)}"
    return True, "ok"


# ---------------------------------------------------------------------------
# Step 2c: worker selection — by file presence, never by flag
# ---------------------------------------------------------------------------


def available_workers() -> dict[str, Path]:
    """Map role -> model path for every worker model actually on disk."""
    found: dict[str, Path] = {}
    for filename, spec in WORKER_MODELS.items():
        path = MODELS_DIR / filename
        if path.exists() and path.stat().st_size > 0:
            found[spec["role"]] = path
    return found


def _pick_worker(shape: str, workers: dict[str, Path]) -> tuple[str, Path] | None:
    """Choose the worker for ``shape``, preferring the specialised one."""
    preference: tuple[str, ...]
    if shape == "single_tool":
        preference = ("tools", "general", "reasoning")
    elif shape in {"extract", "translate_short"}:
        preference = ("general", "tools", "reasoning")
    elif shape == "short_gen":
        preference = ("general", "cleanup", "reasoning")
    else:
        preference = ("general", "reasoning")
    for role in preference:
        if role in workers:
            return role, workers[role]
    return None


# ---------------------------------------------------------------------------
# Step 2d: the generator hook
# ---------------------------------------------------------------------------
#
# Injected rather than imported so the tests can drive every branch without a
# GGUF file or a llama-server process. The production default talks to
# llama-server exactly as gear0 does.
Generator = Callable[[str, str, dict[str, Any]], str]


def _same_model_id(served: Any, model_path: Path) -> bool:
    """Does the endpoint's served-model assertion name ``model_path``?"""
    if not isinstance(served, str) or not served:
        return False
    try:
        from .llama_server import _same_model

        return bool(_same_model(served, str(model_path)))
    except Exception:  # a server double without llama_server helpers
        served_name = served.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
        return served_name == model_path.name.lower()


def _confirm_cleanup(server: Any, model_path: Path) -> str | None:
    """Attempt to stop the owned server; return an error string unless confirmed.

    Confirmed means ``unload()`` exists and returns exactly ``True``. Absent,
    falsy/``None``, or raising cleanup is unconfirmed: the worker may still
    be resident, and no later load may assume its memory is free.
    """
    unload = getattr(server, "unload", None)
    if not callable(unload):
        return f"cleanup not confirmed for {model_path.name}: server has no unload()"
    try:
        result = unload()
    except Exception as exc:
        return f"cleanup not confirmed for {model_path.name}: unload raised {exc}"
    if result is not True:
        return f"cleanup not confirmed for {model_path.name}: unload returned {result!r}"
    return None


def _capture_binding_evidence(server: Any, model_path: Path, port: int) -> dict[str, Any]:
    """Observe-only endpoint-to-child binding evidence (BD-5 preparation).

    Records kernel-level evidence (owned pid + starttime + argv +
    listening-socket inode ownership) on the server object. Never
    raises and never changes dispatch behavior: ``verified`` here is
    evidence for the BD-5 completion review / V5 capture, not a gate
    the chat path depends on yet. Identity assertions from the HTTP
    endpoint alone do not prove ownership (see proc_binding).
    """
    evidence: dict[str, Any] = {
        "verified": False,
        "pid": None,
        "checks": {
            "process_exists": False,
            "starttime_match": None,
            "argv_model_match": None,
            "argv_port_match": None,
            "argv_exact_match": None,
            "listening_socket_owned": None,
            "listening_socket_exclusive": None,
        },
        "error": "no owned pid captured",
    }
    try:
        from .proc_binding import verify_owned_endpoint

        proc = getattr(server, "_proc", None)
        pid = getattr(proc, "pid", None)
        if isinstance(pid, int) and pid > 0:
            owned_argv = getattr(server, "owned_argv", None)
            evidence = verify_owned_endpoint(
                pid,
                model_path=model_path,
                port=int(port),
                expected_starttime=getattr(server, "owned_starttime", None),
                expected_argv=(
                    list(owned_argv)
                    if isinstance(owned_argv, (list, tuple)) and owned_argv
                    else None
                ),
            )
    except Exception as exc:  # noqa: BLE001 - evidence capture is observe-only
        evidence = {"verified": False, "pid": None, "checks": {}, "error": str(exc)}
    try:
        server.endpoint_binding_evidence = evidence
    except Exception:  # noqa: BLE001 - observe-only
        pass
    return evidence


def _assess_memory_release_after_cleanup(
    server: Any, baseline_available_kb: int | None, *, tolerance_kb: int = 0
) -> dict[str, Any]:
    """Observe-only measured memory-release assessment after confirmed cleanup.

    Child exit / a silent port never counts as release: the original
    starttime-pinned pid must be gone and hold no GPU memory (absent
    vendor tooling => unverified). Host MemAvailable vs the pre-spawn
    baseline is recorded as context only — global recovery is not
    per-model proof and does not gate the assessment either way.
    Never raises; stored as ``server.memory_release_evidence``.
    """
    evidence: dict[str, Any] = {
        "verified": False,
        "pid": None,
        "checks": {"pid_absent": None, "gpu_pid_absent": None, "host_memory_within_band": None},
        "error": "no owned pid captured",
    }
    try:
        pid = getattr(server, "owned_pid", None)
        if isinstance(pid, int) and pid > 0:
            from .proc_binding import assess_memory_release, read_mem_available_kb

            def _query_gpu() -> str | None:
                # Invoked by assess_memory_release after its pid-state
                # read, keeping the GPU snapshot close to that state.
                try:
                    import shutil
                    import subprocess

                    exe = shutil.which("nvidia-smi")
                    if not exe:
                        return None
                    ran = subprocess.run(
                        [
                            exe,
                            "--query-compute-apps=pid,used_memory",
                            "--format=csv,noheader,nounits",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        check=False,
                    )
                    return ran.stdout if ran.returncode == 0 else None
                except Exception:  # noqa: BLE001 - missing tooling stays unverified
                    return None

            try:
                tol = int(tolerance_kb)  # malformed option must never mask a reply
            except (TypeError, ValueError):
                tol = 0
            evidence = assess_memory_release(
                pid,
                expected_starttime=getattr(server, "owned_starttime", None),
                baseline_available_kb=baseline_available_kb,
                current_available_kb=read_mem_available_kb(),
                tolerance_kb=tol,
                gpu_query=_query_gpu,
            )
    except Exception as exc:  # noqa: BLE001 - observe-only
        evidence = {"verified": False, "pid": None, "checks": {}, "error": str(exc)}
    try:
        server.memory_release_evidence = evidence
    except Exception:  # noqa: BLE001 - observe-only
        pass
    return evidence


def _llama_generate(model_path: Path, prompt: str, options: dict[str, Any]) -> str:
    """Default generator: one completion from an OWNED per-request llama-server.

    Lifecycle (Phase 1 owned-per-request design): start this instance's own
    server with ``start_ready()``, require ``running()``, require the served
    model identity to match ``model_path``, chat once, then always
    ``unload()`` and require it to confirm. A merely healthy endpoint on the
    port is never trusted: it may be a different model, and this instance
    does not own it, so it must neither receive prompts nor be signalled.
    ``start_ready()`` refuses an occupied port instead of taking it over.

    ``keep_alive`` is still forwarded whenever present (including ``0`` --
    truthiness would drop exactly the value that matters), but it is only a
    hint to the server; terminating the owned process is the enforcement,
    for every residency option. Unconfirmed cleanup raises
    :class:`CleanupUnconfirmed` and discards any answer.

    Residual limit: identity is the endpoint's basename/path assertion and
    the check-then-chat sequence cannot cryptographically bind replies to
    the owned child. That race is documented in
    ``PHASE1_GEAR05_LIFECYCLE_FINDINGS.md``; it is not claimed solved here.
    """
    if _is_latched(model_path):
        raise CleanupUnconfirmed(
            f"cleanup not confirmed for {model_path.name}: an earlier cleanup "
            "for this model was not confirmed; refusing new work until an "
            "operator verifies the worker stopped and clears the latch"
        )

    from .llama_server import LlamaServer

    server = LlamaServer(
        model_path=str(model_path),
        ctx=int(options.get("ctx", 4096)),
        port=int(options.get("port", 8081)),
    )
    messages = [{"role": "user", "content": prompt}]
    kwargs: dict[str, Any] = {"temperature": float(options.get("temperature", 0.2))}
    if options.get("json_mode"):
        kwargs["response_format"] = {"type": "json_object"}
    if options.get("max_tokens"):
        kwargs["max_tokens"] = int(options["max_tokens"])
    # `is not None`, not truthiness: 0 is a meaningful value here.
    if options.get("keep_alive") is not None:
        kwargs["keep_alive"] = int(options["keep_alive"])

    reply_text = ""
    failure: Exception | None = None
    reserved = False
    baseline_available_kb: int | None = None
    try:
        from .proc_binding import read_mem_available_kb

        baseline_available_kb = read_mem_available_kb()
    except Exception:  # noqa: BLE001 - observe-only baseline for memory evidence
        baseline_available_kb = None
    try:
        start_ready = getattr(server, "start_ready", None)
        if not callable(start_ready):
            raise RuntimeError(
                "llama-server does not provide owned startup (start_ready); "
                f"refusing to chat to an unverified endpoint for {model_path.name}"
            )
        _reserve_worker_slot()
        reserved = True
        start_ready(str(model_path))
        running = getattr(server, "running", None)
        if not callable(running):
            raise RuntimeError(
                "llama-server does not expose running(); "
                f"cannot confirm the owned process for {model_path.name}"
            )
        if not running():
            raise RuntimeError(
                f"owned llama-server for {model_path.name} is not running after start"
            )
        # Observe-only kernel binding evidence (BD-5 preparation; see
        # _capture_binding_evidence). Does not gate the chat path yet.
        _capture_binding_evidence(server, model_path, int(options.get("port", 8081)))
        served_strict = getattr(server, "served_model_strict", None)
        served_model = getattr(server, "served_model", None)
        if not callable(served_strict) and not callable(served_model):
            raise RuntimeError(
                "llama-server does not expose served_model(); "
                f"cannot verify model identity for {model_path.name}"
            )
        if callable(served_strict):
            # Prefer strict identity: ambiguous answers (duplicate keys,
            # conflicting fields, multiple models) are refused even if
            # a lenient name extraction would have matched.
            served, ambiguity = served_strict()
            if not _same_model_id(served, model_path):
                raise RuntimeError(
                    f"wrong or unknown model served for {model_path.name}: {served!r} ({ambiguity})"
                )
        else:
            served = served_model()
            if not _same_model_id(served, model_path):
                raise RuntimeError(
                    f"wrong or unknown model served for {model_path.name}: {served!r}"
                )
        reply = server.chat(messages, **kwargs)
        # Post-chat identity re-verification (defense in depth for the
        # check-then-chat window): if the completion response names a
        # serving model and it mismatches, refuse the answer as an ordinary
        # worker failure (cleanup in the finally block still decides
        # latch vs retry). Absent field keeps compatibility with
        # builds/doubles that omit it. Still an endpoint assertion, not
        # binding proof.
        if isinstance(reply, dict):
            served_in_reply = reply.get("model")
            if (
                isinstance(served_in_reply, str)
                and served_in_reply
                and not _same_model_id(served_in_reply, model_path)
            ):
                raise RuntimeError(
                    f"wrong model in chat response for {model_path.name}: {served_in_reply!r}"
                )
        # Post-chat re-capture (observe-only): refreshes stored binding
        # evidence after the chat window so a stale pre-chat snapshot is
        # never the final word for this request.
        _capture_binding_evidence(server, model_path, int(options.get("port", 8081)))
        reply_text = str(reply.get("choices", [{}])[0].get("message", {}).get("content", ""))
    except Exception as exc:
        failure = exc
    finally:
        # Cleanup must be attempted on every path out of the try block,
        # including BaseExceptions (e.g. KeyboardInterrupt), which are not
        # caught above and keep propagating unless cleanup itself fails.
        try:
            cleanup_error = _confirm_cleanup(server, model_path)
            if cleanup_error is not None:
                _latch_cleanup_uncertain(model_path)
                raise CleanupUnconfirmed(cleanup_error) from failure
            # Cleanup confirmed at the process layer; now record *measured*
            # memory-release evidence (observe-only — exit alone is not proof).
            _assess_memory_release_after_cleanup(
                server,
                baseline_available_kb,
                tolerance_kb=options.get("memory_tolerance_kb", 0),
            )
        finally:
            if reserved:
                _release_worker_slot()
    if failure is not None:
        raise failure
    return reply_text


def _generator_for(model_path: Path) -> Generator:
    """Return the callable used to run ``model_path``.

    Module-level so a test (or a future backend swap) can replace it once.
    """
    return lambda prompt, _shape, options: _llama_generate(model_path, prompt, options)


def execute_short(
    user_input: str,
    route_result: dict[str, Any] | None = None,
    *,
    generator: Generator | None = None,
    workers: dict[str, Path] | None = None,
) -> Response:
    """Serve one short task, or report honestly that no worker can.

    ``generator`` and ``workers`` exist for tests; in production both are
    derived from the filesystem.
    """
    started = time.monotonic()
    route = route_result or {}
    shape = str(route.get("task_shape", "general"))
    confidence = route.get("confidence")

    # 1. Is this ours at all?
    if shape not in GEAR05_TASK_SHAPES:
        return _unavailable(f"shape {shape!r} not served by Gear 0.5", shape)

    # 2. Do we trust the shape? A low-confidence guess gets a heavier gear,
    #    not a wrong fast answer.
    try:
        conf = float(confidence) if confidence is not None else None
    except (TypeError, ValueError):
        conf = None
    if conf is not None and conf < CONFIDENCE_THRESHOLD:
        return _unavailable(f"route confidence {conf:.2f} < {CONFIDENCE_THRESHOLD:.2f}", shape)

    # 3. Is there a worker for it?
    available = workers if workers is not None else available_workers()
    picked = _pick_worker(shape, available)
    if picked is None:
        return _unavailable(f"no worker model on disk in {MODELS_DIR}", shape)
    role, model_path = picked

    # 3b. A latched cleanup failure for this model blocks new work until an
    # operator has verified the worker stopped (see clear_cleanup_latch).
    if _is_latched(model_path):
        return _cleanup_blocked(
            f"cleanup not confirmed for {model_path.name}: earlier cleanup was "
            "not confirmed; refusing new work until an operator verifies the "
            "worker stopped",
            shape,
            worker=role,
            model=model_path.name,
        )

    # 4. Run it.
    clean_input = cleanup(user_input)
    prompt = _build_prompt(shape, clean_input)
    spec = WORKER_MODELS.get(model_path.name, {})
    options = {
        "ctx": spec.get("ctx", 4096),
        "json_mode": shape == "single_tool",
        # Forward the manifest residency hint (all current workers: 0). The
        # owned process is terminated regardless; see _llama_generate.
        "keep_alive": spec.get("keep_alive"),
    }
    run = generator or _generator_for(model_path)
    try:
        raw = run(prompt, shape, options)
    except CleanupUnconfirmed as exc:
        return _cleanup_blocked(str(exc), shape, worker=role, model=model_path.name)
    except Exception as exc:  # a dead worker is "unavailable", never a 500
        return _unavailable(f"worker {role} failed: {exc}", shape)

    if not raw or not raw.strip():
        return _unavailable(f"worker {role} returned nothing", shape)

    # 5. Post-process per shape, failing closed on bad output.
    if shape == "single_tool":
        try:
            payload = parse_json_mode(raw)
        except ValueError as exc:
            return _unavailable(f"tool call not parseable: {exc}", shape)
        ok, reason = validate_tool_call(payload)
        if not ok:
            return _unavailable(f"invalid tool call: {reason}", shape)
        return Response(
            text=json.dumps(payload, ensure_ascii=False),
            resolved_at="L0.5",
            metadata={
                "worker": role,
                "model": model_path.name,
                "tool": payload.get("name") or payload.get("tool"),
                "latency_ms": round((time.monotonic() - started) * 1000, 1),
            },
        )

    return Response(
        text=cleanup(raw),
        resolved_at="L0.5",
        metadata={
            "worker": role,
            "model": model_path.name,
            "latency_ms": round((time.monotonic() - started) * 1000, 1),
        },
    )


def _build_prompt(shape: str, user_input: str) -> str:
    """Shape-specific instruction. Short by design: this is a 0.8B worker."""
    if shape == "single_tool":
        return (
            'Emit exactly one JSON object {"name": ..., "arguments": {...}} '
            "choosing one tool for the request. No prose.\n"
            f"Request: {user_input}"
        )
    if shape == "extract":
        return f"Extract the requested fields as compact JSON. No prose.\nText: {user_input}"
    if shape == "translate_short":
        return f"Translate faithfully, preserving names and numbers. Output the translation only.\n{user_input}"
    return f"Answer briefly and directly.\n{user_input}"


def retry_reasoning(user_input: str, context: str | None = None) -> Response:
    """Second attempt on a short task, using the thinking model on demand.

    Loads LFM2.5-1.2B-Thinking with ``keep_alive=0`` so ~1 GB is released as
    soon as the answer is out. Kept out of :func:`execute_short` so a cheap
    answer never pays for a reasoning model it did not need.
    """
    workers = available_workers()
    if "reasoning" not in workers:
        return _unavailable("no reasoning worker on disk", "retry_reasoning")

    model_path = workers["reasoning"]
    if _is_latched(model_path):
        return _cleanup_blocked(
            f"cleanup not confirmed for {model_path.name}: earlier cleanup was "
            "not confirmed; refusing new work until an operator verifies the "
            "worker stopped",
            "retry_reasoning",
            worker="reasoning",
            model=model_path.name,
        )
    prompt = _build_prompt("short_gen", cleanup(user_input))
    if context:
        prompt = f"{prompt}\n\nContext: {cleanup(context)}"
    started = time.monotonic()
    try:
        raw = _llama_generate(
            model_path,
            prompt,
            {"ctx": WORKER_MODELS[model_path.name]["ctx"], "keep_alive": 0, "temperature": 0.1},
        )
    except CleanupUnconfirmed as exc:
        return _cleanup_blocked(
            str(exc), "retry_reasoning", worker="reasoning", model=model_path.name
        )
    except Exception as exc:
        return _unavailable(f"reasoning worker failed: {exc}", "retry_reasoning")
    if not raw or not raw.strip():
        return _unavailable("reasoning worker returned nothing", "retry_reasoning")
    return Response(
        text=cleanup(raw),
        resolved_at="L0.5",
        metadata={
            "worker": "reasoning",
            "model": model_path.name,
            "keep_alive": 0,
            "latency_ms": round((time.monotonic() - started) * 1000, 1),
        },
    )


def backend_status() -> dict[str, str]:
    """Which Gear 0.5 workers are present. Mirrors ``gear0.backend_status()``."""
    workers = available_workers()
    status = {role: "present" for role in workers}
    for spec in WORKER_MODELS.values():
        status.setdefault(spec["role"], "absent")
    return status


# Agent 4 will handle escalation here


__all__ = [
    "CleanupUnconfirmed",
    "CONFIDENCE_THRESHOLD",
    "ESCALATION_MARKER",
    "GEAR05_TASK_SHAPES",
    "MODELS_DIR",
    "Response",
    "WORKER_MODELS",
    "available_workers",
    "backend_status",
    "cleanup",
    "cleanup_uncertain_models",
    "clear_cleanup_latch",
    "latch_file_status",
    "recover_latched_worker",
    "verify_latched_worker_stopped",
    "execute_short",
    "parse_json_mode",
    "retry_reasoning",
    "validate_tool_call",
]
