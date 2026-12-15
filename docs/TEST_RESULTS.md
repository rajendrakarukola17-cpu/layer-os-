# Test Results — RayanOS / rayanos-phase1

**Candidate SHA:** `f51b609` (main)  
**Checkout:** `/tmp/opencode/rayanos-fresh` (fresh clone, clean tree)  
**Test date:** 2026-12-15  
**Environment:** Ubuntu 26.04 LTS (Resolute Raccoon), kernel 7.0.0-48-generic, 8 GiB RAM, 6 vCPUs, 98 GB free disk, VirtualBox VM, GNOME Shell 50.1 (Wayland), systemd 259, Python 3.14.4 (host), Python 3.12.16 venv (tests)

---

## Static Gates (verify_layer.sh)

| Gate | Result |
|---|---|
| bash -n: 10 shell files | PASS |
| shellcheck -S warning | PASS |
| python: files compile | PASS |
| JSON: 2 files valid | PASS |
| imports: celina_pkg internal resolution (F-27) | PASS |
| registry: requires[] all resolve | PASS |
| registry: unit sources exist | PASS |
| secrets: none tracked in git | PASS |
| python: check_deps.py --required-only | PASS |
| preflight.sh (host gate) | SKIP (not target host) |
| self-test: stubbed install/rollback/health | PASS |
| pytest: unit↔code parity | PASS |
| pytest: embeddings HTTP retry | PASS |
| version consistency | PASS |
| tool pins sync | PASS |
| smoke tests | PASS |

**verify_layer: all gates passed**

---

## Protected Hashes

| Check | Result |
|---|---|
| `update_protected_hashes.py --root macubuntu --check` | PASS — 6/6 match |

---

## Model Pinning (RY-03)

| Check | Result |
|---|---|
| `check_pins_file.py models/pins.proposed.json` | REFUSED — 112 problems |
| RESOLVED entries | 4 (smollm2-135m, lfm2.5-1.2b-thinking, qwen2.5-coder-3b, lfm2.5-vl-3b) |
| BLOCKED entries | 28 (20x 401 Unauthorized gated models, 8x path not found) |
| Status | **BLOCKED** — requires HF license acceptance + path corrections |

---

## Full pytest Suite

| Metric | Value |
|---|---|
| Tests | 7,199 |
| Passed | 7,177 |
| Failed | 4 |
| Errors | 0 |
| Skipped | 18 |

### 4 Failures (all environment artifacts, not product bugs)

| Test | Root cause |
|---|---|
| `test_agent5_adversarial_verification.py::test_self_healing_sandbox_strips_ambient_secrets` | bwrap sandbox cannot exec venv python at `/tmp/opencode/...` (sandbox mount doesn't include that path) |
| `test_audit/unit/test_tools_coverage.py::test_set_volume` | No audio stack/PipeWire in this shell context → MagicMock instead of string |
| `test_ecosystem_hardening.py::test_sharness_ai_jail_bwrap_ro_git_and_self_healing_executor` | Same bwrap sandbox venv-path issue |
| `test_gate46_tools_backbone.py::test_open_application_searches_local_desktop_metadata` | Test expects fixture `org.example.diff.desktop`; real GNOME desktop ships `org.gnome.Papers.desktop` |

---

## CI Check-Runs on `f51b609`

All 18 check-runs: **success** or **skipped** (path-filtered). All 7 required branch-protection checks green:
1. Celina CI / test — success
2. Celina CI / lint — success
3. Celina CI / security — success
4. macubuntu Security lint-and-security-tests — success
5. ops-layer macubuntu test suite — success
6. ops-layer install / rollback / health layer — success
7. CodeQL (5 analyzers) — all success

---

## Live Celina Verification

| Component | Result |
|---|---|
| `celina.service` | Active (running, D-Bus org.macubuntu.Celina) |
| `celina-eventd.service` | Active |
| D-Bus introspection | All methods exposed (AskPrompt, GetState, GetStatus, GetPrivacyState, Autonomy, MCP, UndoLast) |
| D-Bus GetState/GetStatus | v4.4, evidence_chain_ok=true, cpu backend |
| D-Bus GetPrivacyState | cam=false, mic=false, screen=false, ok=true |
| GetCapabilitiesSummary | 106 tools across kernel boundaries |
| Same-UID D-Bus call | Valid JSON response |
| Cross-UID D-Bus call (UID 1001 → UID 1000) | Correctly denied fail-closed |
| Tier-2 without broker | Denied (no trusted issuer, as designed) |

---

## Fixes Committed (this session)

| Commit | Fix |
|---|---|
| `f3dd368` | `uninstall.sh` executable bit; `features.registry.json` core post_install path; `smoke_test.sh` uxplay probe (`--version` → `-h`) |
| `f51b609` | `download_models.py`: 4 HF file path corrections confirmed against live HF API tree; `models/pins.proposed.json` and `models/PROVEN

ANCE.md` refreshed from HF API pinning run (4 RESOLVED / 28 BLOCKED) |

---

## Stability Certification — Experimental Features (Stable / Off by Default)

The following experimental features were **tested and verified stable** (289 tests, 0 failures). Per AGENTS.md productionization rule, they **remain off by default** — no default was changed, no code was modified to enable them. Promotion to default-on requires an explicit promotion review (8 steps in AGENTS.md).

| Feature | Config Default | Test Count | Status | Sandbox / Fail-Closed |
|---|---|---|---|---|
| External Web Comms (`web_comms.enabled`) | `enabled: False`, `allowed_hosts: []` | 10 files | STABLE | `net_policy.py`: HTTPS-only, no embedded creds, SSRF/private-IP/metadata blocking, redirect revalidation |
| MCP Servers (`mcp-servers.json`) | All 20 `enabled: false` | 10 files | STABLE | SHA-256 integrity pins; bwrap/docker sandboxes; n8n gated behind `web_comms=true` + net allowlist |
| Tier-2 Actuation (file writes, shell/sandbox, messaging, webhooks, GUI clicks) | `_trusted_issuer_available()` → `False`; no broker client wired | 14 files | STABLE | Fail-closed: denied when broker down/issuer unavailable; zero registered actions |
| Autonomy / Proactive Daemon / Main Brain Escalation | `observe_only: True`; `CELINA_ESCALATION=none` | 10 files | STABLE | Observe-only by default; escalation opt-in via `CELINA_ESCALATION=main_brain_preempt` |

**Not changed:** No config defaults were flipped. All features remain off-by-default. Promotion requires: trusted issuer integration, broker client wiring, G4 socket activation E2E (G4-7), Round 2 P1s, real hardware validation, and explicit promotion review sign-off.

---

## Not Verified (G4 / hardware-dependent)

| Item | Reason |
|---|---|
| RY-03 full pinning | 28 models BLOCKED: 20 need HF license acceptance (gated), 8 need path corrections |
| G4-2 Reboot persistence | Requires VM reboot + snapshot |
| G4-3 Voice E2E | Requires real audio hardware + Ollama model |
| G4-4 Memory pressure | Requires 60-min RSS/swap soak test |
| G4-5 Live GNOME approval UI | Requires live desktop session + screenshots |
| G4-7 Socket activation | Requires broker daemon + LISTEN_FDS test |
| G4-8 Rollback/uninstall | Requires live install + rollback test |

**Release verdict: NOT RELEASE-VERIFIED — NO-GO** (per repo docs; blocked on RY-03 and G4)
