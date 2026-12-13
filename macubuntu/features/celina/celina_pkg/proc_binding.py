"""Linux procfs endpoint-to-child binding + memory-release measurement.

Prepared for BD-5 (not yet a dispatch gate). Honest semantics:

- A served-model assertion from an HTTP endpoint (``/models``, chat
  ``model`` fields) proves only what *some* server on that port claims;
  it does not prove the endpoint is the child this process spawned.
- ``running()``/child-exit proofs are equally insufficient: a supervisor
  can only claim ownership of an endpoint when the kernel ties them
  together. ``verified`` here therefore requires **all** of: the owned
  pid exists, its kernel starttime matches the value captured for that
  pid (guards pid reuse), its argv names the exact model path and port,
  the listening socket inode for the port is present in that pid's
  fd table (``socket:[inode]``), and that pid is the *sole* loopback
  listener on the port (``listening_socket_exclusive``: every listen
  inode for the port belongs to the owned pid). A foreign
  ``SO_REUSEPORT`` listener sharing the port would otherwise pass a
  mere intersection check while the kernel load-balances requests
  between the two sockets.
- Memory release is measured, never inferred from exit: the original
  pid (starttime-pinned) must be gone and the pid must hold no GPU
  memory (vendor query — absent tooling means *unverified*, not
  released). Host ``MemAvailable`` recovery is reported as context
  only: global available-memory movement is not per-model proof (it
  neither verifies release alone nor vetoes per-model pid+GPU
  evidence), so it never gates ``verified``.

Any unavailable measurement (non-Linux, hidepid, missing tables) yields
``None`` for that check and ``verified=False`` — fail-closed by shape.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_SOCKET_RE = re.compile(r"^socket:\[(\d+)\]$")
_INT_RE = re.compile(r"^(\d+)")


def parse_starttime(stat_text: str) -> int | None:
    """Field 22 (starttime) of /proc/<pid>/stat; comm may contain spaces."""
    try:
        rest = stat_text.rsplit(")", 1)[1].split()
        return int(rest[19])
    except (IndexError, ValueError):
        return None


def read_starttime(pid: int, proc_root: Path = Path("/proc")) -> int | None:
    try:
        text = (proc_root / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return parse_starttime(text)


def parse_cmdline(data: bytes) -> list[str]:
    parts = data.decode("utf-8", errors="surrogateescape").split("\x00")
    # Strip exactly one trailing terminator; a legit empty final arg stays.
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def read_cmdline(pid: int, proc_root: Path = Path("/proc")) -> list[str] | None:
    try:
        data = (proc_root / str(pid) / "cmdline").read_bytes()
    except OSError:
        return None
    return parse_cmdline(data)


def _is_loopback_local(local_address: str) -> bool:
    host = local_address.rsplit(":", 1)[0]
    return host in ("0100007F", "00000000000000000000000001000000")


def parse_listen_socket_inodes(text: str, port: int, *, loopback_only: bool = False) -> set[str]:
    """Inodes listening on ``port`` from /proc/net/tcp(6) text (state 0A)."""
    inodes: set[str] = set()
    for line in text.splitlines()[1:]:
        fields = line.split()
        # /proc/net/tcp columns: sl local rem st tx:rx tr tm retrnsmt uid
        # timeout inode ref ... — inode is field 9.
        if len(fields) < 10 or fields[3] != "0A":
            continue
        if loopback_only and not _is_loopback_local(fields[1]):
            continue
        try:
            local_port = int(fields[1].rsplit(":", 1)[1], 16)
        except (IndexError, ValueError):
            continue
        if local_port == port:
            inodes.add(fields[9])
    return inodes


def read_listen_socket_inodes(port: int, proc_root: Path = Path("/proc")) -> set[str] | None:
    """Loopback listeners on ``port`` (tcp+tcp6); None if unreadable."""
    found: set[str] = set()
    readable = False
    for name in ("tcp", "tcp6"):
        try:
            text = (proc_root / "net" / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        readable = True
        found |= parse_listen_socket_inodes(text, port, loopback_only=True)
    return found if readable else None


def pid_socket_inodes(pid: int, proc_root: Path = Path("/proc")) -> set[str] | None:
    """Socket inodes owned by pid; None if the fd dir is unreadable
    (unavailable evidence, distinct from an empty set)."""
    fd_dir = proc_root / str(pid) / "fd"
    inodes: set[str] = set()
    try:
        names = os.listdir(fd_dir)
    except OSError:
        return None
    for name in names:
        try:
            target = os.readlink(fd_dir / name)
        except OSError:
            continue
        match = _SOCKET_RE.match(target)
        if match:
            inodes.add(match.group(1))
    return inodes


def _argv_has_model(argv: list[str], model_path: str) -> bool:
    # Value position only: a foreign binary merely *mentioning* the model
    # path (e.g. as another flag's value or a positional) must not pass.
    for i, tok in enumerate(argv):
        if tok in ("-m", "--model"):
            if i + 1 < len(argv) and argv[i + 1] == model_path:
                return True
        elif tok == f"--model={model_path}":
            return True
    return False


def _argv_has_port(argv: list[str], port: int) -> bool:
    want = str(port)
    for i, tok in enumerate(argv):
        if tok == "--port":
            if i + 1 < len(argv) and argv[i + 1] == want:
                return True
        elif tok == f"--port={want}":
            return True
    return False


def verify_owned_endpoint(
    pid: int | None,
    *,
    model_path: str | Path,
    port: int,
    expected_starttime: int | None = None,
    expected_argv: list[str] | tuple[str, ...] | None = None,
    proc_root: Path = Path("/proc"),
    tcp_text: str | None = None,
) -> dict:
    """Kernel-level binding evidence for ``pid`` serving model/port.

    ``verified`` is True only when every check (including exact argv
    match against the spawn-captured ``expected_argv``) is positively
    True; omitting ``expected_argv`` therefore can never verify —
    token-presence checks alone would pass a foreign binary carrying
    `-m <model> --port <n>` tokens.
    """
    checks: dict[str, bool | None] = {
        "process_exists": False,
        "starttime_match": None,
        "argv_model_match": None,
        "argv_port_match": None,
        "argv_exact_match": None,
        "listening_socket_owned": None,
        "listening_socket_exclusive": None,
    }
    if pid is None or pid <= 0:
        return {
            "verified": False,
            "pid": pid,
            "checks": checks,
            "port_socket_inodes": [],
            "pid_socket_inodes": [],
        }

    current_starttime = read_starttime(pid, proc_root)
    checks["process_exists"] = current_starttime is not None
    if expected_starttime is not None:
        checks["starttime_match"] = (
            current_starttime is not None and current_starttime == expected_starttime
        )

    argv = read_cmdline(pid, proc_root)
    if argv is not None:
        checks["argv_model_match"] = _argv_has_model(argv, str(model_path))
        checks["argv_port_match"] = _argv_has_port(argv, int(port))
        if expected_argv is not None:
            checks["argv_exact_match"] = list(argv) == list(expected_argv)
    # argv None (unreadable cmdline) leaves the argv checks at None:
    # unavailable evidence, distinct from a positively wrong argv.

    if tcp_text is not None:
        port_inodes: set[str] | None = parse_listen_socket_inodes(
            tcp_text, int(port), loopback_only=True
        )
    else:
        port_inodes = read_listen_socket_inodes(int(port), proc_root)
    own_inodes = pid_socket_inodes(pid, proc_root)
    if port_inodes is None or own_inodes is None:
        checks["listening_socket_owned"] = None
        checks["listening_socket_exclusive"] = None
    elif not checks["process_exists"]:
        checks["listening_socket_owned"] = False
        checks["listening_socket_exclusive"] = False
    else:
        checks["listening_socket_owned"] = bool(port_inodes & own_inodes)
        # Exclusivity: ownership of *a* listen socket is not ownership of
        # the port. With SO_REUSEPORT a foreign listener on the same port
        # shares the request stream, so verified requires every loopback
        # listen inode for the port to belong to the owned pid.
        checks["listening_socket_exclusive"] = bool(port_inodes) and port_inodes <= own_inodes

    # Re-read starttime after all other reads: a change means the pid's
    # incarnation turned over mid-call (TOCTOU) — never verified.
    if read_starttime(pid, proc_root) != current_starttime:
        checks["starttime_match"] = False
    return {
        "verified": all(v is True for v in checks.values()),
        "pid": pid,
        "checks": checks,
        "port_socket_inodes": sorted(port_inodes or []),
        "pid_socket_inodes": sorted(own_inodes or []),
    }


def parse_rss_kb(status_text: str) -> int | None:
    for line in status_text.splitlines():
        if line.startswith("VmRSS:"):
            match = _INT_RE.search(line.split(":", 1)[1].strip())
            return int(match.group(1)) if match else None
    return None


def read_rss_kb(pid: int, proc_root: Path = Path("/proc")) -> int | None:
    try:
        text = (proc_root / str(pid) / "status").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return parse_rss_kb(text)


def parse_mem_available_kb(meminfo_text: str) -> int | None:
    for line in meminfo_text.splitlines():
        if line.startswith("MemAvailable:"):
            match = _INT_RE.search(line.split(":", 1)[1].strip())
            return int(match.group(1)) if match else None
    return None


def read_mem_available_kb(proc_root: Path = Path("/proc")) -> int | None:
    try:
        text = (proc_root / "meminfo").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return parse_mem_available_kb(text)


def parse_gpu_memory_csv(text: str) -> dict[int, int]:
    """Parse `nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits`.

    Header lines are skipped; ``[N/A]`` rows are ignored (unknown, not 0).
    """
    result: dict[int, int] = {}
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            pid = int(parts[0])
        except ValueError:
            continue
        match = _INT_RE.search(parts[1])
        if match:
            result[pid] = int(match.group(1))
    return result


def _gpu_pid_absent(*, text: str, pid: int) -> bool | None:
    """False if a parseable GPU row exists for pid; None if its row is
    present but memory is unknown (e.g. ``[N/A]``); True if no row."""
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        try:
            row_pid = int(parts[0])
        except ValueError:
            continue
        if row_pid != pid:
            continue
        return False if _INT_RE.search(parts[1]) else None
    return True


def assess_memory_release(
    pid: int,
    *,
    expected_starttime: int | None = None,
    baseline_available_kb: int | None = None,
    current_available_kb: int | None = None,
    tolerance_kb: int = 0,
    gpu_csv_text: str | None = None,
    gpu_query: object = None,
    proc_root: Path = Path("/proc"),
) -> dict:
    """Measured memory-release assessment for the original (starttime-pinned) pid.

    Child exit alone is never sufficient: GPU residue must be measured,
    and a missing measurement is ``None`` (unverified). ``verified``
    requires per-model evidence (pid absent + no GPU memory for pid);
    ``host_memory_within_band`` is global context only and does not
    gate ``verified`` in either direction.
    """
    current_starttime = read_starttime(pid, proc_root)
    if expected_starttime is None:
        # Without the spawn-time identity pin, "absent" is unknowable:
        # the pid number may have been recycled and already exited again.
        pid_absent: bool | None = None
    elif current_starttime is None:
        pid_absent = True
    elif current_starttime != expected_starttime:
        pid_absent = True  # original process gone; pid reused by another
    else:
        pid_absent = False

    if gpu_csv_text is None and gpu_query is not None:
        # Query after the pid-state read above so the GPU snapshot is as
        # close as possible to the pinned-process state it assesses.
        try:
            gpu_csv_text = gpu_query()  # type: ignore[operator]
        except Exception:  # noqa: BLE001 - tooling failure stays unverified
            gpu_csv_text = None
    gpu_pid_absent: bool | None
    if gpu_csv_text is None:
        gpu_pid_absent = None
    else:
        gpu_pid_absent = _gpu_pid_absent(text=gpu_csv_text, pid=pid)

    host_within_band: bool | None
    if baseline_available_kb is None or current_available_kb is None:
        host_within_band = None
    else:
        host_within_band = abs(current_available_kb - baseline_available_kb) <= tolerance_kb

    checks: dict[str, bool | None] = {
        "pid_absent": pid_absent,
        "gpu_pid_absent": gpu_pid_absent,
        "host_memory_within_band": host_within_band,
    }
    return {
        # Per-model evidence gates verified; the global host band is
        # context only (see docstring) and never gates in either direction.
        "verified": pid_absent is True and gpu_pid_absent is True,
        "host_band_is_context_only": True,
        "pid": pid,
        "checks": checks,
        "current_rss_kb": read_rss_kb(pid, proc_root),
    }


__all__ = [
    "assess_memory_release",
    "parse_cmdline",
    "parse_gpu_memory_csv",
    "parse_listen_socket_inodes",
    "parse_mem_available_kb",
    "parse_rss_kb",
    "parse_starttime",
    "pid_socket_inodes",
    "read_cmdline",
    "read_listen_socket_inodes",
    "read_mem_available_kb",
    "read_rss_kb",
    "read_starttime",
    "verify_owned_endpoint",
]
