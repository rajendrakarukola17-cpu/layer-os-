# Phase 1 — Real llama-server Binding Evidence (2026-12-12)

## Test execution

**Command**: `wsl -d Ubuntu -u root -- bash /mnt/c/Users/USER/AppData/Local/Temp/opencode/run_guest_test.sh`
**Guest**: QEMU KVM, Ubuntu 26.04.1, disposable overlay
**Guest boot ID**: `3865a958-23fd-49fa-b920-432eaad29f75`
**Exit code**: 0
**Logs**: stdout captured in terminal; no persistent log file (guest overlay is disposable)

## Artifacts used (from quarantine — hash-verified before transfer)

| Artifact | SHA-256 | Size | Source | License |
|----------|---------|------|--------|---------|
| `smollm2-135m-q4_k_m.gguf` | `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d` | 105,454,432 B | `bartowski/SmolLM2-135M-Instruct-GGUF` (HF) | apache-2.0 (card tag) |
| `llama-b13171-bin-ubuntu-x64.tar.gz` | `9dfd06783e12d2d03db426fa77497f380acea847b8b3ce1c24b9d6b11b401e9b` | 23,947,989 B | `ggerganov/llama.cpp` nightly b13171 (GitHub) | MIT |

Both digests matched pre-recorded expected values before transfer. Local hash match = consistency with source only, NOT independent proof of trust.

## Results

### Model load
- llama-server started with `--host 127.0.0.1 --port 8080 -m /home/tester/smollm2-135m-q4_k_m.gguf -c 512 -t 2`
- VmRSS grew from 3932 kB to 166700 kB — **confirmed actual model load**
- Server PID: 3311, starttime field-22: 1762

### Endpoint health
- `GET http://127.0.0.1:8080/health` → HEALTH OK

### Chat completion
- `POST http://127.0.0.1:8080/completion` with `{"prompt": "The capital of France is", "n_predict": 10}` → working response ("Paris. Paris is the political, cultural, and...")

### verify_owned_endpoint (BD-5/G01 binding evidence)

| Check | Result |
|-------|--------|
| verified | **True** |
| process_exists | True |
| starttime_match | True (starttime-pinned: 1762, guards pid reuse) |
| argv_model_match | True (`-m /home/tester/smollm2-135m-q4_k_m.gguf`) |
| argv_port_match | True (`--port 8080`) |
| argv_exact_match | True (full argv matches spawn capture) |
| listening_socket_owned | True (port inode 25603 ∈ pid fd inodes [25603]) |
| port_socket_inodes | ['25603'] |
| pid_socket_inodes | ['25603'] |

**This is real endpoint-to-child binding evidence on a real llama-server instance.** The kernel ties the listening socket (inode 25603) to the pid (3311) via the fd table, and the starttime matches the spawn-captured value. `verified=True` requires all checks to be positively True — no token-presence shortcut.

### Memory release after unload (BD-5/G01)

| Check | Result |
|-------|--------|
| verified | False (gpu_pid_absent=None — no GPU in VM) |
| pid_absent | **True** (process 3311 terminated after SIGTERM; starttime no longer present in /proc) |
| gpu_pid_absent | None (no GPU query available in VM — documented as unverified context per proc_binding.py docs, not a failure) |
| host_memory_within_band | None (not gated — global MemAvailable is context only) |

**Per-model evidence**: pid_absent=True confirms the starttime-pinned process is gone. GPU memory could not be measured (VM has no GPU) — this is documented as unverified context, not false evidence. A GPU-enabled host is needed for complete BD-5 memory-release criteria.

## Evidence limitations

1. **Quarantine artifacts only**: smollm2 + llama-server b13171 were downloaded to quarantine and hash-verified, but NOT pinned. No pins changed; no production use.
2. **No GPU in VM**: host/GPU memory-release cannot be fully assessed; gpu_pid_absent=None
3. **Same-source hash**: digests match publisher-published values; no independent signatures/mirrors
4. **Disposable VM**: guest overlay preserved but ephemeral; results reproducible on fresh VM with same artifacts

## Conclusion for BD-5/G01

Endpoint-to-child binding on a real llama-server is **verified: True** with starttime-pinned pid, exact argv match, and socket inode ownership. Per-model memory-release (pid absent) is confirmed. Host/GPU memory-release needs a GPU-enabled host. This constitutes real (not fixture) evidence for G01/BD-5 binding criteria.
