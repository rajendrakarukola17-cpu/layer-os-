"""Bounded, isolated MCP stdio RPC behavior using child-process fixtures."""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "features" / "celina"))

from celina_pkg.autonomy import mcp_loader  # noqa: E402


def _fake_bwrap(tmp_path: Path) -> str:
    stub = tmp_path / "bwrap-stub"
    stub.write_text(
        '#!/bin/sh\nwhile [ "$#" -gt 0 ] && [ "$1" != "--" ]; do shift; done\n'
        'shift\nexec "$@"\n',
        encoding="utf-8",
    )
    stub.chmod(0o700)
    return str(stub)


def _loader(tmp_path: Path, specs: dict[str, dict[str, object]]) -> mcp_loader.MCPLoader:
    cfg = tmp_path / "mcp.json"
    cfg.write_text(json.dumps({"mcpServers": specs}), encoding="utf-8")
    return mcp_loader.MCPLoader(config_path=cfg, bwrap_bin=_fake_bwrap(tmp_path))


def _server_script(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / f"{name}.py"
    path.write_text(body, encoding="utf-8")
    return path


def test_stdio_skips_invalid_startup_line_and_reads_jsonrpc_response(tmp_path: Path) -> None:
    script = _server_script(
        tmp_path,
        "banner_server",
        """import json, sys
for line in sys.stdin:
    req = json.loads(line)
    if 'id' not in req:
        continue
    method = req.get('method')
    result = {'protocolVersion': '2026-07-28'} if method == 'server/discover' else {'tools': []}
    if method == 'tools/list':
        print('server startup banner: ready', flush=True)
    print(json.dumps({'jsonrpc': '2.0', 'id': req['id'], 'result': result}), flush=True)
""",
    )
    loader = _loader(
        tmp_path,
        {"banner": {"enabled": True, "command": sys.executable, "args": [str(script)]}},
    )
    try:
        assert loader._stdio_rpc("banner", "tools/list", {}, timeout=3) == {"tools": []}
    finally:
        loader.stop_all()


def test_stdio_rejects_unterminated_oversized_response_line(tmp_path: Path) -> None:
    script = _server_script(
        tmp_path,
        "oversize_server",
        "import sys, time\nsys.stdout.write('x' * (8 * 1024 * 1024 + 16))\n"
        "sys.stdout.flush()\ntime.sleep(5)\n",
    )
    loader = _loader(
        tmp_path,
        {"oversize": {"enabled": True, "command": sys.executable, "args": [str(script)]}},
    )
    try:
        with pytest.raises(RuntimeError, match="response line exceeds"):
            loader._stdio_rpc("oversize", "tools/list", {}, timeout=5)
    finally:
        loader.stop_all()


def test_slow_stdio_rpc_does_not_block_another_server(tmp_path: Path) -> None:
    ready = tmp_path / "slow-ready"
    slow_script = _server_script(
        tmp_path,
        "slow_server",
        f"""import json, sys, time
ready = {str(ready)!r}
for line in sys.stdin:
    req = json.loads(line)
    if 'id' not in req:
        continue
    method = req.get('method')
    if method == 'tools/list':
        open(ready, 'w').write('ready')
        time.sleep(1.5)
    result = {{'protocolVersion': '2026-07-28'}} if method == 'server/discover' else {{'tools': []}}
    print(json.dumps({{'jsonrpc': '2.0', 'id': req['id'], 'result': result}}), flush=True)
""",
    )
    fast_script = _server_script(
        tmp_path,
        "fast_server",
        """import json, sys
for line in sys.stdin:
    req = json.loads(line)
    if 'id' not in req:
        continue
    method = req.get('method')
    result = {'protocolVersion': '2026-07-28'} if method == 'server/discover' else {'tools': []}
    print(json.dumps({'jsonrpc': '2.0', 'id': req['id'], 'result': result}), flush=True)
""",
    )
    loader = _loader(
        tmp_path,
        {
            "slow": {"enabled": True, "command": sys.executable, "args": [str(slow_script)]},
            "fast": {"enabled": True, "command": sys.executable, "args": [str(fast_script)]},
        },
    )
    slow_errors: list[BaseException] = []

    def slow_call() -> None:
        try:
            loader._stdio_rpc("slow", "tools/list", {}, timeout=4)
        except BaseException as exc:  # capture a thread exception for the assertion below
            slow_errors.append(exc)

    worker = threading.Thread(target=slow_call)
    worker.start()
    deadline = time.monotonic() + 3
    try:
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists(), "slow server did not reach its intentionally delayed RPC"
        started = time.monotonic()
        assert loader._stdio_rpc("fast", "tools/list", {}, timeout=2) == {"tools": []}
        assert time.monotonic() - started < 1.0
        worker.join(timeout=4)
        assert not worker.is_alive()
        assert slow_errors == []
    finally:
        loader.stop_all()
        worker.join(timeout=4)


def test_dead_stdio_server_is_replaced_on_the_next_request(tmp_path: Path) -> None:
    starts = tmp_path / "starts"
    script = _server_script(
        tmp_path,
        "restart_server",
        f"""import json, sys
p = {str(starts)!r}
try: n = int(open(p).read()) + 1
except (FileNotFoundError, ValueError): n = 1
open(p, 'w').write(str(n))
for line in sys.stdin:
    req = json.loads(line)
    if 'id' not in req:
        continue
    method = req.get('method')
    if method == 'tools/list' and n == 1:
        raise SystemExit(0)
    result = {{'protocolVersion': '2026-07-28'}} if method == 'server/discover' else {{'tools': []}}
    print(json.dumps({{'jsonrpc': '2.0', 'id': req['id'], 'result': result}}), flush=True)
""",
    )
    loader = _loader(
        tmp_path,
        {"restart": {"enabled": True, "command": sys.executable, "args": [str(script)]}},
    )
    try:
        with pytest.raises(RuntimeError, match="closed stdout"):
            loader._stdio_rpc("restart", "tools/list", {}, timeout=3)
        assert loader._stdio_rpc("restart", "tools/list", {}, timeout=3) == {"tools": []}
        assert starts.read_text(encoding="utf-8") == "2"
    finally:
        loader.stop_all()
