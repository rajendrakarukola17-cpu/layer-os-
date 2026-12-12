"""Endpoint-to-child binding + memory-release assessment (BD-5 preparation).

Binding "verified" requires ALL of: owned pid exists, kernel starttime
matches the value captured for that pid (pid-reuse guard), argv names the
exact model + port, and the listening socket inode for the port is owned
via the pid's fd table. Anything unavailable => unverified (None), never
assumed. Memory release similarly requires measured evidence: child exit
or a silent port alone never counts as release.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

from celina_pkg import gear05, proc_binding as pb

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="procfs binding is Linux-only")

TCP_SAMPLE = (
    "  sl  local_address rem_address   st tx_queue tr tm->when retrnsmt   uid  timeout inode\n"
    "   0: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000"
    "     0        0 11111 1 0000000000000000 100 0 0 10 0\n"
    "   1: 0100007F:1F91 00000000:0000 0A 00000000:00000000 00:00000000 00000000"
    "     0        0 22222 1 0000000000000000 100 0 0 10 0\n"
    "   2: 0100007F:1F92 0100007F:9C40 01 00000000:00000000 00:00000000 00000000"
    "     0        0 33333 1 0000000000000000 100 0 0 10 0\n"
)


def _stat_text(pid: int = 4242, starttime: int = 987654321) -> str:
    # comm deliberately contains a space and parentheses (worst case parse).
    rest = ["S"] + ["0"] * 18 + [str(starttime)] + ["0"] * 30
    return f"{pid} (llama server) {' '.join(rest)}\n"


def test_parse_starttime_handles_spaced_comm():
    assert pb.parse_starttime(_stat_text()) == 987654321
    assert pb.parse_starttime("garbage") is None


def test_parse_cmdline_splits_nul():
    assert pb.parse_cmdline(b"llama-server\x00-m\x00/m.gguf\x00") == [
        "llama-server", "-m", "/m.gguf",
    ]
    assert pb.parse_cmdline(b"") == []


def test_parse_listen_socket_inodes_filters_port_and_state():
    assert pb.parse_listen_socket_inodes(TCP_SAMPLE, 8080) == {"11111"}
    assert pb.parse_listen_socket_inodes(TCP_SAMPLE, 8081) == {"22222"}
    # 8082 appears only as an established (01) socket: not listening.
    assert pb.parse_listen_socket_inodes(TCP_SAMPLE, 8082) == set()
    assert pb.parse_listen_socket_inodes(TCP_SAMPLE, 9999) == set()


def test_pid_socket_inodes_reads_fd_symlinks(tmp_path):
    fd_dir = tmp_path / "4242" / "fd"
    fd_dir.mkdir(parents=True)
    os.symlink("socket:[11111]", fd_dir / "3")
    os.symlink("pipe:[999]", fd_dir / "4")
    os.symlink("socket:[22222]", fd_dir / "5")
    assert pb.pid_socket_inodes(4242, proc_root=tmp_path) == {"11111", "22222"}
    assert pb.pid_socket_inodes(9999, proc_root=tmp_path) is None


def test_parse_cmdline_preserves_trailing_empty_arg():
    assert pb.parse_cmdline(b"a\x00\x00") == ["a", ""]


def test_verify_requires_loopback_listener(tmp_path):
    root = _fake_proc(tmp_path)
    anyaddr = TCP_SAMPLE.replace("0100007F:1F90", "00000000:1F90")
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555,
        expected_argv=["llama-server", "-m", "/models/m.gguf", "--port", "8080"],
        proc_root=root, tcp_text=anyaddr,
    )
    assert ev["checks"]["listening_socket_owned"] is False
    assert ev["verified"] is False


def test_verify_unreadable_cmdline_is_unavailable_not_false(tmp_path):
    root = _fake_proc(tmp_path)
    (root / "4242" / "cmdline").unlink()
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555,
        expected_argv=["llama-server", "-m", "/models/m.gguf", "--port", "8080"],
        proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert ev["checks"]["argv_model_match"] is None
    assert ev["verified"] is False


def test_assess_gpu_query_callable_and_failure(tmp_path):
    root = _fake_proc(tmp_path)
    out = pb.assess_memory_release(
        4242, expected_starttime=999, baseline_available_kb=100000,
        current_available_kb=100000, tolerance_kb=1024,
        gpu_query=lambda: "777, 128\n", proc_root=root,
    )
    assert out["checks"]["gpu_pid_absent"] is True
    assert out["verified"] is True

    def boom():
        raise RuntimeError("nvidia-smi absent")

    out2 = pb.assess_memory_release(
        4242, expected_starttime=999, baseline_available_kb=100000,
        current_available_kb=100000, tolerance_kb=1024,
        gpu_query=boom, proc_root=root,
    )
    assert out2["checks"]["gpu_pid_absent"] is None
    assert out2["verified"] is False


def _fake_proc(tmp_path: Path, *, starttime: int = 555, argv=("llama-server", "-m", "/models/m.gguf", "--port", "8080"), inodes=("11111",)):
    pid_dir = tmp_path / "4242"
    (pid_dir / "fd").mkdir(parents=True)
    (pid_dir / "stat").write_text(_stat_text(4242, starttime))
    (pid_dir / "cmdline").write_bytes(b"\x00".join(a.encode() for a in argv) + b"\x00")
    for i, inode in enumerate(inodes):
        os.symlink(f"socket:[{inode}]", pid_dir / "fd" / str(3 + i))
    return tmp_path


def test_verify_owned_endpoint_verified_only_when_all_pass(tmp_path):
    root = _fake_proc(tmp_path)
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555,
        expected_argv=["llama-server", "-m", "/models/m.gguf", "--port", "8080"],
        proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert ev["verified"] is True
    assert ev["checks"]["listening_socket_owned"] is True


def test_verify_competing_listener_on_port_is_not_exclusive(tmp_path):
    """A second listen inode on the same port (e.g. foreign SO_REUSEPORT)
    must fail exclusivity even though the owned pid owns one listener:
    the kernel would share the request stream between the two sockets."""
    root = _fake_proc(tmp_path)  # pid 4242 owns inode 11111 only
    competing = TCP_SAMPLE + (
        "   3: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000"
        "     0        0 99999 1 0000000000000000 100 0 0 10 0\n"
    )
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555,
        expected_argv=["llama-server", "-m", "/models/m.gguf", "--port", "8080"],
        proc_root=root, tcp_text=competing,
    )
    assert ev["checks"]["listening_socket_owned"] is True
    assert ev["checks"]["listening_socket_exclusive"] is False
    assert ev["verified"] is False
    assert ev["port_socket_inodes"] == ["11111", "99999"]


def test_verify_owned_endpoint_requires_expected_argv(tmp_path):
    root = _fake_proc(tmp_path)
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555, proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert ev["checks"]["argv_exact_match"] is None
    assert ev["verified"] is False


def test_verify_owned_endpoint_model_only_counts_in_value_position(tmp_path):
    foreign = ("evil", "-m", "/tmp/other.gguf", "--note", "/models/m.gguf",
               "--port", "8080", "/models/m.gguf")
    root = _fake_proc(tmp_path, argv=foreign)
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555, expected_argv=list(foreign),
        proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert ev["checks"]["argv_model_match"] is False
    assert ev["verified"] is False


def test_verify_owned_endpoint_rereads_starttime_at_end(tmp_path, monkeypatch):
    root = _fake_proc(tmp_path)
    real_read = pb.read_starttime
    values = iter([555, 556])

    def flaky_read(pid, proc_root=Path("/proc")):
        return next(values, 556)

    monkeypatch.setattr(pb, "read_starttime", flaky_read)
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555,
        expected_argv=["llama-server", "-m", "/models/m.gguf", "--port", "8080"],
        proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert ev["checks"]["starttime_match"] is False
    assert ev["verified"] is False
    assert real_read(4242, proc_root=root) == 555


@pytest.mark.parametrize("starttime,argv,port,inodes_tcp,expect_key", [
    (556, ("llama-server", "-m", "/models/m.gguf", "--port", "8080"), 8080, TCP_SAMPLE, "starttime_match"),
    (555, ("llama-server", "-m", "/models/other.gguf", "--port", "8080"), 8080, TCP_SAMPLE, "argv_model_match"),
    (555, ("llama-server", "-m", "/models/m.gguf", "--port", "9999"), 8080, TCP_SAMPLE, "argv_port_match"),
    (555, ("llama-server", "-m", "/models/m.gguf", "--port", "8080"), 8080, TCP_SAMPLE.replace("11111", "77777"), "listening_socket_owned"),
])
def test_verify_owned_endpoint_any_mismatch_unverified(tmp_path, starttime, argv, port, inodes_tcp, expect_key):
    root = _fake_proc(tmp_path, starttime=starttime, argv=argv)
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=port,
        expected_starttime=555, expected_argv=list(argv),
        proc_root=root, tcp_text=inodes_tcp,
    )
    assert ev["checks"][expect_key] is False
    assert ev["verified"] is False


def test_verify_owned_endpoint_argv_exact_when_expected(tmp_path):
    exact = ("llama-server", "-m", "/models/m.gguf", "--port", "8080")
    root = _fake_proc(tmp_path, argv=exact + ("--extra",))
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555, expected_argv=list(exact),
        proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert ev["checks"]["argv_exact_match"] is False
    assert ev["verified"] is False

    root2 = _fake_proc(tmp_path / "second", argv=exact)
    ev2 = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555, expected_argv=list(exact),
        proc_root=root2, tcp_text=TCP_SAMPLE,
    )
    assert ev2["checks"]["argv_exact_match"] is True
    assert ev2["verified"] is True


def test_verify_owned_endpoint_requires_starttime_and_live_pid(tmp_path):
    root = _fake_proc(tmp_path)
    ev = pb.verify_owned_endpoint(
        4242, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=None, proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert ev["checks"]["starttime_match"] is None
    assert ev["verified"] is False
    dead = pb.verify_owned_endpoint(
        31337, model_path=Path("/models/m.gguf"), port=8080,
        expected_starttime=555, proc_root=root, tcp_text=TCP_SAMPLE,
    )
    assert dead["checks"]["process_exists"] is False
    assert dead["verified"] is False


def test_rss_and_memavailable_parsers():
    assert pb.parse_rss_kb("Name:\tx\nVmRSS:\t  2048 kB\n") == 2048
    assert pb.parse_rss_kb("Name:\tx\n") is None
    assert pb.parse_mem_available_kb("MemTotal: 1 kB\nMemAvailable:   4096 kB\n") == 4096
    assert pb.parse_mem_available_kb("") is None


def test_gpu_csv_parser():
    assert pb.parse_gpu_memory_csv("1234, 512\n5678, 1024\n") == {1234: 512, 5678: 1024}
    assert pb.parse_gpu_memory_csv("pid, used_memory [MiB]\n1234, 512\n") == {1234: 512}
    assert pb.parse_gpu_memory_csv("1234, [N/A]\n") == {}
    assert pb.parse_gpu_memory_csv("") == {}


def test_assess_memory_release_requires_measurements(tmp_path):
    root = _fake_proc(tmp_path)  # pid 4242 "exists" in fake proc
    missing = pb.assess_memory_release(
        4242, expected_starttime=555, baseline_available_kb=100000,
        current_available_kb=100000, tolerance_kb=1024, gpu_csv_text=None,
        proc_root=root,
    )
    assert missing["checks"]["pid_absent"] is False
    assert missing["checks"]["gpu_pid_absent"] is None
    assert missing["verified"] is False

    released = pb.assess_memory_release(
        4242, expected_starttime=999, baseline_available_kb=100000,
        current_available_kb=99500, tolerance_kb=1024, gpu_csv_text="777, 128\n",
        proc_root=root,
    )
    # starttime mismatch => original pid is gone (no reuse confusion)
    assert released["checks"]["pid_absent"] is True
    assert released["checks"]["gpu_pid_absent"] is True
    assert released["checks"]["host_memory_within_band"] is True
    assert released["verified"] is True

    gpu_held = pb.assess_memory_release(
        4242, expected_starttime=999, baseline_available_kb=100000,
        current_available_kb=100000, tolerance_kb=1024, gpu_csv_text="4242, 2048\n",
        proc_root=root,
    )
    assert gpu_held["checks"]["gpu_pid_absent"] is False
    assert gpu_held["verified"] is False


def test_assess_host_band_is_context_not_per_model_proof(tmp_path):
    """Global MemAvailable outside the band must not veto per-model evidence,
    and inside-band alone must never verify without pid+GPU evidence."""
    root = _fake_proc(tmp_path)
    out_of_band = pb.assess_memory_release(
        4242, expected_starttime=999, baseline_available_kb=100000,
        current_available_kb=50000, tolerance_kb=1024, gpu_csv_text="777, 128\n",
        proc_root=root,
    )
    assert out_of_band["checks"]["host_memory_within_band"] is False
    assert out_of_band["verified"] is True  # pid gone + no GPU mem for pid

    band_only = pb.assess_memory_release(
        4242, expected_starttime=999, baseline_available_kb=100000,
        current_available_kb=100000, tolerance_kb=1024, gpu_csv_text=None,
        proc_root=root,
    )
    assert band_only["checks"]["host_memory_within_band"] is True
    assert band_only["verified"] is False  # GPU unknown => unverified


@pytest.mark.skipif(not Path("/proc/net/tcp").exists(), reason="no procfs net table")
def test_live_socket_binding_against_real_child():
    code = (
        "import socket, sys, time\n"
        "port = int(sys.argv[sys.argv.index('--port') + 1])\n"
        "s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        "s.bind(('127.0.0.1', port)); s.listen(1)\n"
        "time.sleep(60)\n"
    )
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    cmd = [sys.executable, "-c", code, "-m", "/models/m.gguf", "--port", str(port)]
    proc = subprocess.Popen(
        cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 15
        starttime = None
        while time.monotonic() < deadline:
            starttime = pb.read_starttime(proc.pid)
            if starttime is not None:
                break
            time.sleep(0.1)
        assert starttime is not None
        ev = None
        while time.monotonic() < deadline + 15:
            ev = pb.verify_owned_endpoint(
                proc.pid, model_path=Path("/models/m.gguf"), port=port,
                expected_starttime=starttime, expected_argv=list(cmd),
            )
            if ev["verified"]:
                break
            time.sleep(0.2)
        assert ev is not None and ev["verified"] is True, ev
        wrong = pb.verify_owned_endpoint(
            proc.pid, model_path=Path("/models/m.gguf"), port=port,
            expected_starttime=starttime + 1, expected_argv=list(cmd),
        )
        assert wrong["verified"] is False
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.mark.skipif(not Path("/proc/net/tcp").exists(), reason="no procfs net table")
def test_live_reuseport_competitor_breaks_exclusivity():
    """Real-kernel proof: with two SO_REUSEPORT listeners on one port,
    the owned pid still owns a listen socket but is no longer verified."""
    code = (
        "import socket, sys, time\n"
        "port = int(sys.argv[sys.argv.index('--port') + 1])\n"
        "s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        "s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)\n"
        "s.bind(('127.0.0.1', port)); s.listen(1)\n"
        "time.sleep(60)\n"
    )
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    cmd = [sys.executable, "-c", code, "-m", "/models/m.gguf", "--port", str(port)]
    owned = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    foreign = None
    try:
        deadline = time.monotonic() + 15
        starttime = None
        ev = None
        while time.monotonic() < deadline:
            starttime = pb.read_starttime(owned.pid)
            if starttime is None:
                time.sleep(0.1)
                continue
            ev = pb.verify_owned_endpoint(
                owned.pid, model_path=Path("/models/m.gguf"), port=port,
                expected_starttime=starttime, expected_argv=list(cmd),
            )
            if ev["verified"]:
                break
            time.sleep(0.2)
        assert ev is not None and ev["verified"] is True, ev
        assert ev["checks"]["listening_socket_exclusive"] is True
        foreign = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        # Wait until the foreign listener is visible in the port table
        # (two distinct listen inodes), then re-verify the owned pid.
        ev2 = None
        while time.monotonic() < deadline + 15:
            ev2 = pb.verify_owned_endpoint(
                owned.pid, model_path=Path("/models/m.gguf"), port=port,
                expected_starttime=starttime, expected_argv=list(cmd),
            )
            if len(ev2["port_socket_inodes"]) >= 2:
                break
            time.sleep(0.2)
        assert ev2 is not None and len(ev2["port_socket_inodes"]) >= 2, ev2
        assert ev2["checks"]["listening_socket_owned"] is True
        assert ev2["checks"]["listening_socket_exclusive"] is False
        assert ev2["verified"] is False
    finally:
        owned.terminate()
        owned.wait(timeout=10)
        if foreign is not None:
            foreign.terminate()
            foreign.wait(timeout=10)


def test_gear05_capture_evidence_is_observe_only():
    fake = types.SimpleNamespace(_proc=None, owned_starttime=None)
    ev = gear05._capture_binding_evidence(fake, Path("/models/m.gguf"), 8080)
    assert ev["verified"] is False
    assert fake.endpoint_binding_evidence is ev


def test_assess_requires_expected_starttime_for_pid_absent(tmp_path):
    empty = tmp_path / "emptyproc"
    empty.mkdir()
    out = pb.assess_memory_release(
        4242, expected_starttime=None, baseline_available_kb=100000,
        current_available_kb=100000, tolerance_kb=1024,
        gpu_csv_text="777, 128\n", proc_root=empty,
    )
    assert out["checks"]["pid_absent"] is None
    assert out["verified"] is False


def test_assess_gpu_unknown_row_is_unverified(tmp_path):
    root = _fake_proc(tmp_path)
    out = pb.assess_memory_release(
        4242, expected_starttime=999, baseline_available_kb=100000,
        current_available_kb=100000, tolerance_kb=1024,
        gpu_csv_text="4242, [N/A]\n", proc_root=root,
    )
    assert out["checks"]["pid_absent"] is True
    assert out["checks"]["gpu_pid_absent"] is None
    assert out["verified"] is False


@pytest.mark.skipif(not Path("/proc/net/tcp").exists(), reason="no procfs net table")
def test_gear05_capture_with_owned_argv_live():
    code = (
        "import socket, sys, time\n"
        "port = int(sys.argv[sys.argv.index('--port') + 1])\n"
        "s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        "s.bind(('127.0.0.1', port)); s.listen(1)\n"
        "time.sleep(60)\n"
    )
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    cmd = [sys.executable, "-c", code, "-m", "/models/m.gguf", "--port", str(port)]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 15
        starttime = None
        while time.monotonic() < deadline:
            starttime = pb.read_starttime(proc.pid)
            if starttime is not None:
                time.sleep(0.3)
                break
            time.sleep(0.1)
        fake = types.SimpleNamespace(
            _proc=types.SimpleNamespace(pid=proc.pid),
            owned_starttime=starttime, owned_argv=list(cmd),
        )
        ev = gear05._capture_binding_evidence(fake, Path("/models/m.gguf"), port)
        assert ev["verified"] is True, ev
        assert fake.endpoint_binding_evidence is ev
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_llama_server_captures_owned_identity_at_spawn(monkeypatch):
    from celina_pkg import llama_server

    class FakeProc:
        def __init__(self):
            self.pid = os.getpid()
            self.stderr = None

        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    fake = FakeProc()
    monkeypatch.setattr(llama_server.subprocess, "Popen", lambda *a, **k: fake)
    server = llama_server.LlamaServer(
        model_path="/models/m.gguf", port=18081, ready_timeout_s=0.2,
    )
    with pytest.raises((RuntimeError, TimeoutError)):
        server.load("/models/m.gguf")
    assert server.owned_pid == fake.pid
    assert server.owned_argv
    assert server.owned_argv[0] == server.binary
    assert "-m" in server.owned_argv and "/models/m.gguf" in server.owned_argv
    assert server.owned_starttime == pb.read_starttime(fake.pid)
    assert server.owned_starttime is not None
    # Retained after unload (load() already unloaded on timeout): still set.
    assert server.owned_pid == fake.pid


def test_llama_generate_malformed_tolerance_does_not_mask_reply(monkeypatch, tmp_path):
    from celina_pkg import llama_server

    model = tmp_path / "m.gguf"

    class FakeServer:
        def __init__(self, model_path=None, ctx=4096, port=8081):
            self.model_path = model_path

        def start_ready(self, _p):
            pass

        def running(self):
            return True

        def served_model_strict(self):
            return (str(model), "")

        def chat(self, messages, **kwargs):
            return {"model": str(model),
                    "choices": [{"message": {"content": "hello"}}]}

        def unload(self):
            return True

    monkeypatch.setattr(llama_server, "LlamaServer", FakeServer)
    monkeypatch.setattr(gear05, "_is_latched", lambda _p: False)
    out = gear05._llama_generate(
        model, "hi", {"memory_tolerance_kb": "abc"},
    )
    assert out == "hello"
