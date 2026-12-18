# Experimental features and their defaults

Rule: **nothing ships on by default unless it is stable and has a passing
test.** Every entry here defaults to **off** and must be enabled explicitly.
Enabling one does not upgrade it to stable; the evidence column says what has
actually been verified.

| Feature | Enable with | Default | Evidence / limit |
| --- | --- | --- | --- |
| Arch-Router (GGUF via llama-server) for Gear 0 routing | `CELINA_GEAR0_ARCH_ROUTER_ENABLED=1` | off | Heuristic fallback is comprehensive; GGUF path not verified on this VM |
| Gear 0.5 micro-classify / smolLM auto attempt | `CELINA_GEAR05_AUTO_ENABLED=1` | off | Micro lifecycle tests exist; real model run skipped (`CELINA_VOICE_REAL`/models absent) |
| L1 semantic response cache | `CELINA_L1_RESPONSE_CACHE_ENABLED=1` | off | Scoped by conversation + backend; unit-tested, no production hit-rate measured |
| Background / swarm commands (`/bg`, `/swarm`, `/jobs`) | `CELINA_SWARM_BACKGROUND_ENABLED=1` | off | Dry-run + dispatched worker exercised; no long-run soak |
| Main Brain escalation | `CELINA_ESCALATION=none\\|main_brain_preempt\\|orchestrator\\|main_brain` | `none` | Wiring/refusal tests; requires a Main Brain GGUF |
| Full-duplex voice pipeline upgrade | `ENABLE_VOICE_PIPELINE_UPGRADE=true` | off | Extras are unpinned PyPI packages (see `LIMITATIONS.md`); no real-model E2E |
| `/dev/uinput` synthetic input | `CELINA_EXPERIMENTAL_UINPUT=1` | off | Opt-in; discouraged in favour of AT-SPI2/portal |
| Admission-gate prototype | import only (`admission_gate.py`) | not wired | Design doc + prototype tests; no runtime path |
| Cross-process admission prototype | import only (`admission_gate_xproc.py`) | not wired | Design doc + prototype tests; no runtime path |
| Journaled install-publish coordinator | import only (`install_coordinator.py`) | not wired | Kill-matrix prototype tests; installer does not call it |
| Template-fidelity artifact studio | import only (`artifact_studio.py`) | not wired | No caller, no test |
| KV-cache prefix pinning | import only (`llm/prefix_cache.py`) | not wired | No caller, no test |
| Predictive preloader | import only (`proactive/neural_preloader.py`) | not wired | No caller, no test |
| Tier B Apple protocol research | `tools/experimental-deep-stack.sh` | off | Lab-only; excluded from `install.sh` |
| Speculative Gear 0 drafting | not implemented | n/a | Listed for future work only |

Wired-but-unreferenced modules are also recorded in `AUDIT.md` at the
repository root. Deleting or wiring them is tracked there; this document only
states their status.
