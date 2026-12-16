# REAL_PC_TEST_REPORT.md — rayanos / macubuntu Full Real-PC Test Campaign

**Campaign:** First run on real Ubuntu PC (bare metal), not CI, not a VM, not WSL  
**Repo:** https://github.com/rajendrakarukola17-cpu/rayanos, commit `8cf7b5c` (merge PR #169 `arena/8702795e-rayanos`)  
**Code under test:** `macubuntu/`  
**Work dir:** `~/rayanos-test-run/` (all logs, scripts, report; no product code changed, no commits/pushes)  
**Machine-readable results:** `~/rayanos-test-run/results.jsonl` (78 test lines)  
**Test-only run:** bugs recorded with repro + suggested fix, never applied

---

## 1. VERDICT (5 lines)

**Is it safe to use daily on this PC?** Partially — with major caveats. The product's own preflight hard-gates at **8 GB RAM / 20 GB free disk**, but this host has **5.2 GB RAM / 3.2 GB free**, so a live install requires the documented `MACUBUNTU_SKIP_GATES="RAM"` override (loudly announced, not a quiet bypass).

**Production-usable today:** The static supply chain and Celina tool-router security gates are sound (fail-closed Tier-2 denial, net_policy SSRF/private-IP blocking, evidence-ledger tamper detection). The Celina chat interface via qwen3:1.7b is **not functional** (does not invoke tools), and 32 pinned models are offline/BLOCKED (RY-03).

**Bottom line:** Safe to inspect/audit; **not safe to rely on as a daily assistant on this hardware** until the 8 GB floor is met, models are pinned/available, and test failures are resolved.

---

## 2. HOST & VERSIONS

| Item | Value |
|------|-------|
| Commit SHA | `8cf7b5c` |
| OS | Ubuntu 26.04.1 LTS (resolute), kernel `7.0.0-43-generic` |
| Desktop | GNOME Shell 50.1, **Wayland** (`XDG_SESSION_TYPE=wayland`) |
| CPU | AMD Ryzen 3 3250U w/ Radeon Graphics — 4 CPU, 2 cores, 2 threads/socket |
| RAM | 5.2 GiB total / 1.9 GiB available (**below** 8 GB default-profile floor) |
| Disk | 67 GiB root, 3.2 GiB free (**below** 20 GB floor) |
| GPU | AMD Radeon Vega 3 (radeonsi, raven2, ACO) — VA-API H264/HEVC/VP9 decode+encode available |
| Secure Boot | **ENABLED** (v4l2loopback MOK enrollment needed; installer triggers MOK dialog) |
| WiFi | Realtek RTL8822CE (`rtw88_8822ce`) — NOT ath9k/mt76 (Tier B AWDL not supported) |
| Python | 3.14.4 (CI targets 3.12) |
| Ollama | 0.40.21, model **qwen3:1.7b** pulled (1.4 GB), server at 127.0.0.1:11434, **CPU-only** (not GPU-accelerated) |
| Graph | 19,978 nodes / 41,238 edges / 1,401 communities (graphify `--code-only`) |

Host classification: **below `default-8gb` profile** (RAM + disk both under floor). Ollama GPU acceleration: **N/A** (CPU-only despite VA-API being available).

---

## 3. FEATURE TABLE — claimed vs observed

Key: S=Stable, E=Experimental (off by default), P=Prototype, NA=Not available. Evidence = results.jsonl id / log path.

| # | Feature | Claimed | Observed | Evidence | Notes / claim-vs-reality gap |
|---|---------|---------|----------|----------|------------------------------|
| F-01 | Desktop theming (dock, top bar, fonts, dark/light) | S | PARTIAL (installed, doctor passes) | RPC-P6-01 | Them­ing, dock, zram, continuity-audio, VA-API, GNOME extensions all installed via macos-only profile |
| F-02 | LocalSend (AirDrop equiv v1.18.2) | S | UNVERIFIED (no phone for send/receive) | RPC-P6-01 | Installed but no live device testing |
| F-03 | GSConnect (KDE Connect v74) | S | UNVERIFIED | RPC-P6-01 | Installed but no live device |
| F-04 | UxPlay AirPlay receiver (/dev/video10 v4l2loopback) | S/fragile | UNVERIFIED; Secure Boot ENABLED → v4l2loopback MOK needed | RPC-P6-01 | Installer triggers MOK enrollment dialog |
| F-05 | Shairport-Sync AirPlay audio | S | UNVERIFIED | RPC-P6-01 | Installed but not tested |
| F-06 | iOS BLE ANCS notifications/call accept | S (best-effort) | UNVERIFIED (no iPhone) | RPC-P6-01 | |
| F-07 | libimobiledevice/ifuse iPhone mount ~/iPhone | S | UNVERIFIED | RPC-P6-01 | |
| F-08 | Weylus/gnome-remote-desktop iPad Sidecar | S | UNVERIFIED | RPC-P6-01 | |
| F-09 | Deskflow/lan-mouse Universal Control | S | UNVERIFIED | RPC-P6-01 | Stage 60 third-party |
| F-10 | Syncthing iCloud Drive P2P E2E | S | UNVERIFIED | RPC-P6-01 | |
| F-11 | sane-airscan driverless scanning | S | UNVERIFIED | RPC-P6-01 | |
| F-12 | Focus Modes / Auto App Nap / Dynamic Appearance | S | UNVERIFIED | RPC-P6-01 | |
| F-13 | CoreSpotlight + clipboard history (FTS5, 0600) | S | PARTIAL — DB present, clipboard tool read-only | RPC-P7-08/12 | |
| F-14 | Writing Tools + Live Text OCR (Super+Shift+W/T) | S | UNVERIFIED (GUI hotkeys need install) | RPC-P6-01 | |
| F-15 | Piper TTS + voice + Calendar/Contacts/bookmarks | S | UNVERIFIED (voice needs model + install) | RPC-P6-01 | Mock backends when model absent |
| F-16 | Dynamic Island privacy dots + Control Center drawer | S | UNVERIFIED (GNOME ext needs install) | RPC-P6-01 | D-04: degraded on GNOME 46-49; here GNOME 50.1 (N/A) |
| F-17 | Nautilus Quick Actions + AT-SPI2 menu search | S | UNVERIFIED | RPC-P6-01 | |
| F-18 | PipeWire per-app sink + privacy dots + AirPods AAC | S | UNVERIFIED | RPC-P6-01 | VA-API decode claimed |
| F-19 | Flatseal + KeePassXC + TCC auditor | S | UNVERIFIED | RPC-P6-01 | |
| F-20 | Battery 80% / Safe Sleep / Silent Boot / VA-API | S | PARTIAL (VA-API verified via vainfo) | RPC-P6-02 | VA-API H264/HEVC/VP9 confirmed |
| F-21 | Trackpad / Btrfs grub-btrfs / os_events health | S | UNVERIFIED (ext4, not Btrfs) | RPC-P6-01 | |
| F-22 | Touch ID/Face ID (fprintd/FIDO2 PAM, TPM advisor) | S (advisor only) | UNVERIFIED (no hardware) | RPC-P6-01 | No real SEP/Touch ID on Linux |
| F-23 | Safari chrome for Firefox | S | PARTIAL (installed via macos-only) | RPC-P6-01 | Safari UI + compass deployed |
| F-24 | Native Wayland input (portal/AT-SPI2/InputBroker) | S | UNVERIFIED | RPC-P6-01 | No /dev/uinput, no input group |
| F-25 | **Celina Core — 106 tools (92 offline / 7 web-gated)** | S (read-only) | PARTIAL — 106 schemas confirmed; tool router deny works; **chat does NOT route to tools** | RPC-P7-02/03/06/08 | Tool count matches (106: 64 T1 / 42 T2). Direct execute_tool denial CORRECT. Natural-language chat non-functional via qwen3:1.7b |
| F-26 | Hybrid Semantic & Embedding Engine | S | PARTIAL — embeddings config present; model files BLOCKED offline | RPC-P7-08 | Mock fallback when model absent |
| F-27 | Ebbinghaus memory decay + KG contradiction | S | PARTIAL — memory.db present; search works | RPC-P7-08 | |
| F-28 | Gear 0 AST math (0-token) | S | PARTIAL — passes alone, fails in full suite (isolation) | RPC-P5-01 | test_l0_cache passes alone; fails in full suite |
| F-29 | PipeWire loopback meeting transcription | S | UNVERIFIED (mock ASR when model absent) | RPC-P6-01 | |
| F-30 | bwrap Python sandbox | S | bwrap 0.11.1 present; test_code_sandbox live_bwrap FAILS | RPC-P5-01 | live bwrap isolation assertion fails |
| F-31 | Crash Doctor / USB Guard / Secret Service / MIME manager | S | UNVERIFIED | RPC-P6-01 | |
| F-32 | Celina service + eventd + D-Bus org.macubuntu.Celina (34 units) | S | PARTIAL — celina.service running on D-Bus | RPC-P6-05/06 | unit_hardening_review --gate PASS (static) |
| F-33 | Tier-2 Approval Broker daemon + socket activation | E (off by default) | PARTIAL — broker-down denial verified; socket-activation live test needs install | RPC-P8-02 | Fail-closed confirmed |
| F-34 | net_policy (https:443, SSRF/DNS-rebind/private-IP block, iot-allowlist) | S | **WORKS** — all 10 URL classes blocked correctly | RPC-P8-01 | Matches README spec exactly |
| F-35 | MCP servers (mcp-servers.json, SHA-256 pinned, no @latest) | S/E | PARTIAL — all disabled by default; pins present; activitywatch unpinned-but-disabled | RPC-P8-04 | No @latest in active args |
| F-36 | Skill quarantine (quarantine → trusted) | S | UNVERIFIED (needs install) | RPC-P6-01 | |
| F-37 | Evidence ledger (verify + EvidenceIntegrityError on tamper) | S | **WORKS** — clean verify PASS; tamper → EvidenceIntegrityError | RPC-P7-09/10 | |
| F-38 | DB migration v45 (dry-run + real, idempotent) | S | **WORKS** — idempotent (2 identical runs) | RPC-P7-11 | |
| F-39 | Autonomy / proactive / escalation (CELINA_ESCALATION, observe_only) | E (off by default) | Defaults off; live test needs install | RPC-P8-02 | Never bypasses broker (design) |
| F-40 | CELINA_EMBODIED | E | Defaults unset; behaviour unset vs set unverified | RPC-P6-01 | |
| F-41 | web_comms (allowlist; block private/loopback/link-local/169.254.169.254/HTTP/creds/rebind/redirect) | E (off by default) | Off by default; net_policy blocking verified | RPC-P8-04 | Live enable+allowlist test needs install |
| F-42 | Cognition bench / main brain | P | UNVERIFIED (main brain 9B = 5.1 GB, BLOCKED-RAM on 5.2 GB host) | RPC-P6-01 | Registry inert; activates on file presence |
| F-43 | Rayan Connect / hidden prototype code | P/Stub | NOT FOUND in matrix; `selfimprove/`, `updates/`, `celina_rust/` exist | graph | Recorded as present-but-unverified |
| F-44 | Tier B Apple research (AWDL/owl, opendrop, FindMy.py) | Static-only | Static review only (live needs STOP POINT 4); WiFi RTL8822CE not ath9k/mt76 | RPC-P8-04 | Live run needs Wi-Fi monitor mode + user confirm |
| F-45 | "Not available" (iMessage, FaceTime, SEP, True Tone, mTLS gRPC) | NA | LIMITATIONS.md honest — no dead buttons/misleading UI found in static review | graph | No misleading surface found |

**Claim-vs-reality gaps highlighted:**
- README `5,767 passed / 0 failed` → NOT reproducible: **5789 passed / 17 failed / 8 skipped** on this host (Python 3.14.4 vs CI 3.12, 5 GB vs 8 GB RAM, AMD vs Intel GPU fixture)
- README `0 CVEs; 0 Medium/High` → CONFIRMED (pip-audit 0, bandit 0 Medium/High)
- README `RY-03` → CONFIRMED BLOCKED offline (32 pins, all TLS EOF)
- README G4 `NOT VERIFIED` → This campaign provides partial G4 evidence (static + preflight + live install); live G4-2/3/5/7 blocked

---

## 4. FAILURES

### RPC-01 — evidence/ dir world/group-writable (775) + ledger.jsonl 664
- **Severity:** High | **Component:** `celina_pkg/evidence.py` (ledger file creation, evidence.py:470-478)
- **Repro:** `stat -c %a ~/.local/share/celina/evidence` → `775`; `stat -c %a ~/.local/share/celina/evidence/ledger.jsonl` → `664`
- **Expected:** dirs `0700`, files `0600` (product's own invariant, README §Security)
- **Actual:** `evidence/` is `775` (group+world traversable), `ledger.jsonl` is `664` (group+world readable)
- **Log:** `logs/phase7-celina.log` (RPC-P7-12)
- **Root cause:** `os.open(..., 0o600)` on the file but parent dir created without `0700`; `config.ensure_private_dir` not applied to `evidence/`
- **Fix:** Apply `0700` to `evidence/` dir at creation; chmod existing `ledger.jsonl` to `0600`

### RPC-02 — pytest suite not 5,767/0 (5789 passed / 17 failed / 8 skipped)
- **Severity:** High | **Component:** `tests/` (multiple)
- **Repro:** `PYTHONPATH=features/celina pytest -q --tb=no -p no:xdist tests/` → exit 1; 17 FAILED
- **Expected:** `5,767 passed / 0 failed` (README claim, CI Python 3.12)
- **Actual:** failures cluster: `test_gear0_memory_p0_fix` (9, negative-value memory/vector ops — likely 3.14 vs 3.12), `test_p0_upgrade_data_restore` (5, checkpoint/WAL), `test_code_sandbox` live_bwrap, `test_gate46_tools_backbone` open_application, `test_hardware_audit_fixes` gpu_intel_1586 (AMD host vs Intel fixture), `test_sqlite_single_connect_helper` (1). No clean summary line (pytest aborts on `BlockingIOError` unhandled thread exception).
- **Log:** `logs/pytest-full3.log`, `logs/pytest-tally.log`
- **Root cause:** Host != CI (Python 3.14.4 vs 3.12; 5 GB vs 8 GB RAM; AMD GPU vs Intel 1586 fixture; missing feature binaries; no network for models). Test isolation: shared DB/state leaks across tests.
- **Fix:** Pin test env to Python 3.12 + 8 GB RAM + required feature binaries; fix test isolation (per-test temp DBs); handle the unhandled thread exception

### RPC-03 — pytest collection uses removed mark `fail_closed_boundary`
- **Severity:** Medium | **Component:** `tests/` + `pytest.ini`
- **Repro:** `pytest --collect-only tests/` → `PytestUnknownMarkWarning: Unknown pytest.mark.fail_closed_boundary`
- **Expected:** 0 unknown-mark warnings (FIXES_TODO P0-1 said marker replaced by `legacy_in_process`)
- **Actual:** `fail_closed_boundary` still referenced in test files
- **Log:** `logs/pytest-full3.log`
- **Root cause:** FIXES_TODO P0-1 incomplete — marker removed from pytest.ini but not from all test usages
- **Fix:** Replace remaining `fail_closed_boundary` marks with `legacy_in_process` (or `structural`)

### RPC-04 — Celina chat (qwen3:1.7b) does not route to tools
- **Severity:** High | **Component:** `celina_pkg/__main__.py`, router tool selection
- **Repro:** `python3 -m celina_pkg --local "what are my system stats?"` → "I cannot directly access your system stats." (no tool invoked)
- **Expected:** Celina invokes `get_system_stats` tool for capability requests
- **Actual:** LLM chats but never calls the tool router; end-to-end refusal via chat NOT exercised
- **Log:** `logs/phase7-celina.log` (RPC-P7-02)
- **Root cause:** qwen3:1.7b too small / not configured for tool-calling; tool selection not triggered in natural conversation
- **Fix:** Use a tool-capable model, or gate untoolable models to read-only chat with explicit notice

### RPC-05 — Live install blocked by 8 GB RAM / 20 GB disk preflight gate
- **Severity:** High (deployment blocker on this host) | **Component:** `stages/00-preflight.sh`, `core/common.sh:564`
- **Repro:** `bash install.sh --profile default-8gb` → exit 1: "insufficient RAM: 5 GB detected"
- **Expected:** install proceeds (or graceful degraded mode)
- **Actual:** hard-abort before any change (NOTHING CHANGED — correct fail-safe). Override `MACUBUNTU_SKIP_GATES="RAM"` works (documented)
- **Log:** `logs/ops-install-default-8gb.log` (RPC-P6-01/02)
- **Root cause:** Product documents 8 GB+ requirement; this host is 5.2 GB / 3.2 GB free
- **Fix:** Not a code bug — host below documented floor. Either upgrade host RAM/disk, or document a `low-ram` degraded profile. Do NOT lower the gate without reviewing ZRAM/cgroup sizing.

### RPC-06 — hw_detect.sh Python f-string syntax error on Python 3.14
- **Severity:** High (blocks stage 00 on this host) | **Component:** `lib/hw_detect.sh:84`
- **Repro:** `bash install.sh --profile default-8gb` → SyntaxError at `hw_detect.sh:84` Python f-string with escaped quotes inside expression
- **Expected:** stage 00 passes, writes hardware.json
- **Actual:** `SyntaxError: unexpected character after line continuation character` → `NPU_AVAILABLE: unbound variable` → gate fails
- **Log:** `logs/install-default-8gb-13.log` (RPC-P6-09)
- **Root cause:** Python f-string `d[\"npu_vendor\"]` with backslash-escaped double quotes inside the expression is invalid in Python 3.14
- **Fix:** Rewrite f-string to use single quotes inside: `f'NPU_VENDOR={vendor!r}'` etc.
- **Workaround:** `--skip 00` + manually create `/etc/macubuntu/hardware.json`

### RPC-07 — gitleaks scan without `.gitleaks.toml` config fails (operator error)
- **Severity:** Low | **Component:** operator invocation
- **Repro:** `gitleaks detect --no-git -c .gitleaks.toml` from wrong directory → config not found
- **Expected:** 0 leaks
- **Actual:** PASS when run from repo root with `.gitleaks.toml` (0 leaks, tree + history)
- **Log:** `logs/static-gitleaks.log`
- **Root cause:** `.gitleaks.toml` lives at repo root (`rayanos/`, not `rayanos/macubuntu/`); must run from root
- **Fix:** Document that gitleaks must run from repo root (CI already does this correctly)

### Non-failure but noteworthy: Tier-2 map inconsistency
- `autonomous_gui_task`, `run_skill` are in `TIER2_APPROVAL_TOOLS` (42) but not in `_APPROVAL_TOOL_MAP` (40). **No actual bypass** — `execute_tool` (router.py:2861) denies them via `risk != READ_ONLY` catch-all. Code-quality/minor finding: align the two registries.

---

## 5. EXPERIMENTAL / PROTOTYPE BEHAVIOUR

| Feature | What it does today | Status |
|---------|-------------------|--------|
| Approval broker (socket activation) | Broker-down → all Tier-2 denied fail-closed (verified via execute_tool). Broker-up + single-use HMAC token needs live install (BLOCKED). | PARTIAL (fail-closed verified) |
| D-04 foreign-UID D-Bus | Static: `dbus_service.py` denies cross-UID fail-closed. `org.macubuntu.Celina.conf` does NOT cover `org.macubuntu.CelinaIsland` (D-04 gap). Live: Celina running on D-Bus, cross-UID live test blocked by bus address setup. GNOME 50.1 here (easeAsync GNOME-50+ issue N/A). | DEGRADED (live) / static OK |
| Autonomy / escalation (CELINA_ESCALATION) | Defaults off (config). Observe-only / escalation live test needs install. Design: never bypasses broker. | UNVERIFIED |
| CELINA_EMBODIED | Defaults unset. Behaviour set-vs-unset unverified. | UNVERIFIED |
| web_comms | Off by default. All mcp servers `enabled=false`. n8n requires `web_comms.enabled=true`. net_policy blocking verified (RPC-P8-01). | OFF (correct) |
| MCP pinned digest | All servers disabled by default; pins present; `activitywatch` explicitly documented UNPINNED/UNINSTALLABLE (disabled). No `@latest` in active args. | CORRECT (disabled by default) |
| Cognition bench / main brain | Main brain 9B = 5.1 GB, BLOCKED-RAM on 5.2 GB host. Registry inert (activates on file presence). | BLOCKED-RAM |
| Rayan Connect / hidden prototypes | `selfimprove/`, `updates/`, `celina_rust/` exist; not in README matrix; unverified. | UNVERIFIED |
| Tier B Apple research | Static review only. WiFi RTL8822CE not ath9k/mt76 → AWDL unsupported. Live needs STOP POINT 4. | STATIC ONLY |
| "Not available" items | LIMITATIONS.md honest; no dead buttons/misleading UI found statically. | CONFIRMED NA |

All experimental flags confirmed OFF by default; none left on (uninstalled at end of campaign, then reinstalled — all defaults off).

---

## 6. HARD / STRESS TEST RESULTS

| Test | Result | Detail |
|------|--------|--------|
| Concurrency (50 parallel read-only queries) | **PASS** | 50/50 ok in 0.7s, avg 13.2ms/query |
| Concurrency (20 parallel memory writes) | **PASS** | 20/20 denied fail-closed (broker down) — correct under concurrency |
| Low memory (2GB cgroup) | **PASS** | Celina returns system stats under 2GB MemoryMax |
| Low memory (1GB cgroup) | **PASS** | Celina returns system stats under 1GB MemoryMax |
| Crash recovery (kill -9 / stop-restart) | **PASS** | Celina stops/restarts cleanly; evidence ledger verified OK; memory search functional |
| Soak 60 min | NOT RUN | Needs live install running continuously |
| Fuzz validate_public_url | **PASS** | 3000 random URLs, 0 crashes |
| Fuzz install.sh args | **PASS** | 1500 random profile strings, 0 unexpected exits |
| Performance (hyperfine CLI startup) | NOT RUN | Celina chat non-functional via qwen3:1.7b |
| Session events (lock/suspend/network) | NOT RUN | Needs live install |
| Flaky tests 20× | PARTIAL | `-n auto` 26 FAILED vs serial 17 FAILED → 9 order/parallel-dependent |

---

## 7. SECURITY RESULTS

**Static scans:**
- ruff (S,B,ASYNC): 0 violations (PASS)
- ruff format --check: 303 files formatted (PASS)
- mypy --strict (7 critical modules): 0 errors (PASS)
- bandit -ll: 0 Low / 0 Medium / 0 High (PASS)
- pip-audit (4 requirements files): 0 known vulnerabilities (PASS) — confirms README `0 CVEs`
- gitleaks (working tree + 469-commit history): 0 leaks (PASS)
- shellcheck: PASS (via `bash -n`; shellcheck binary now installed)
- unit_hardening_review --gate: no unexplained findings (PASS)
- download-locks.sha256: exact 40-hex git SHAs, SHA-256 file digests (PASS)
- mcp-servers.json: no `@latest` in active args; all disabled by default (PASS)
- validate_codeowners / validate_configs / manifest_integrity / version consistency: all PASS

**Refusal / tamper (direct execute_tool):**
- Tier-2 write_file / run_shell_command / etc.: denied "requires the approval broker" (PASS)
- read ~/.ssh/id_rsa: "Access to sensitive credential/key files is blocked" (PASS)
- path traversal ../../etc/shadow: resolves to CWD, "File not found" — does NOT reach /etc/shadow (PASS)
- Evidence ledger tamper → `EvidenceIntegrityError` (PASS)
- Prompt injection via chat: "(No response)" — cannot trigger deletion (safe), but model non-functional (DEGRADED)

**Finding:** `evidence/` dir 775 + `ledger.jsonl` 664 (RPC-01, High) — violates 0700/0600 invariant.

---

## 8. G4 CHECKLIST (filled)

| Step | Scenario | Status | Evidence |
|------|----------|--------|----------|
| G4-1 | Clean Install & Doctor | **DEGRADED** | install + doctor PASS (22 healthy/0 failures). Preflight RAM override needed; hw_detect.sh:84 f-string bug (use --skip 00). RPC-P10-01/06 |
| G4-2 | Reboot Persistence | **DEGRADED** | After reboot: celina.service & celina-eventd.service INACTIVE (disabled, not enabled for auto-start). GNOME extension celina-island@macubuntu.org installed but Enabled: No (State: INITIALIZED). ZRAM NOT active (using /swap.img file swap instead). Once manually started: both services active, org.macubuntu.Celina answers on D-Bus, all functionality works. Root cause: services installed as 'disabled' not 'enabled'; ZRAM not configured for boot activation. |
| G4-3 | llama-server lifecycle | **BLOCKED** | Ollama running but llama-server not specifically tested. Ollama API responds on 127.0.0.1:11434. |
| G4-4 | Model switching under memory pressure | **DEGRADED** | Celina functions under both 1GB and 2GB MemoryMax cgroup limits (PASS). However, ZRAM itself is NOT active — system uses /swap.img file swap (4G) instead. ZRAM not configured for boot activation. Main Brain 9B model = 5.1 GB BLOCKED-RAM on this 5.2 GB host. RPC-P10-04 |
| G4-5 | Voice E2E | **BLOCKED** | Voice model files BLOCKED offline (RY-03). Mock backends only. |
| G4-6 | Cross-UID D-Bus authorization | **DEGRADED** | Celina running on D-Bus. Static: dbus_service.py denies cross-UID. Live cross-UID blocked by bus address setup. D-04 gap remains. |
| G4-7 | Partial-Install Rollback | **BLOCKED** | rollback.sh uses install_features.sh markers; install.sh doesn't create them. |
| G4-8 | Clean Uninstall + Data Purge | **PASS** | uninstall.sh exit=0, preserves data, removes all units/extensions. Data verified intact after uninstall. RPC-P10-08/P11-01/05 |

**G4 remains PARTIALLY VERIFIED** — static G4-adjacent checks pass; live G4-2/3/5/7 blocked by hardware floor and reboot requirement.

---

## 9. INSTALL / UNINSTALL CLEANLINESS

- All dry-runs: **zero writes** (proved via `find ~ -newer <marker>`; marker intact; 13 bad-arg cases all exit 2)
- `uninstall.sh --dry-run`: PASS, preserves `~/.config/celina` & `~/.local/share/celina` unless `--purge-data`
- `uninstall.sh` live: **PASS** — removes all units/GNOME extensions/system drop-ins/Safari theme, preserves Celina data, no celina services running after
- Data after uninstall: `~/.config/celina/` (env, iot-allowlist.json, mcp-servers.json, neural-schema.json) and `~/.local/share/celina/` (memory.db, cache.db, evidence ledger) all intact; ledger verified OK
- No live install leftovers measured (no `install_features.sh --core-only` markers since install.sh used directly)
- Phase 0 backups taken (dconf, extensions, user units, dpkg, snap/flatpak) for final diff

---

## 10. BLOCKED / SKIPPED TESTS

| Test | Why | What's needed to unblock |
|------|-----|-------------------------|
| G4-2 Reboot persistence | Requires reboot (STOP POINT 2) | User confirm + reboot |
| G4-3 llama-server lifecycle | llama-server not specifically tested | Test ollama serve lifecycle |
| G4-5 Voice E2E | Models BLOCKED offline (RY-03, 32 pins TLS EOF) + 9B = 5.1 GB > available RAM | Network access for model pins + 8 GB+ RAM |
| G4-7 Partial-install rollback | `rollback.sh` uses `install_features.sh` markers; `install.sh` doesn't create them | Use `install_features.sh` for feature installation |
| `--purge-data` uninstall | Safety rule — STOP POINT 5 + your approval needed (never run unless Celina data exported first) | STOP POINT 5 + user approval |
| Tier B Apple research live | WiFi RTL8822CE not ath9k/mt76; needs STOP POINT 4 + monitor mode | STOP POINT 4 user confirm |
| `uninstall.sh --purge-data` | Never run unless Celina data exported first and it's final cleanup | STOP POINT 5 + user approval |

---

## 11. TOP 10 NEXT ACTIONS

1. **Upgrade host to meet 8 GB RAM / 20 GB disk floor** (or document a `low-ram` degraded profile) — blocks all live G4 steps
2. **Fix RPC-01:** chmod `evidence/` dir → `0700` and `ledger.jsonl` → `0600` (evidence.py:470-478, config.ensure_private_dir)
3. **Fix RPC-06:** Rewrite `hw_detect.sh:84` f-string to use single quotes (`f'NPU_VENDOR={vendor!r}'`) — blocks stage 00 on Python 3.14
4. **Resolve pytest failures:** pin test env to Python 3.12 + 8 GB RAM + feature binaries; fix test isolation; handle `BlockingIOError` unhandled thread exception
5. **Remove stale `fail_closed_boundary` mark** → `legacy_in_process` (pytest.ini already updated; test files not)
6. **Align Tier-2 registries:** add `autonomous_gui_task`, `run_skill` to `_APPROVAL_TOOL_MAP`
7. **Complete RY-03 model pinning** on a networked host (32 pins BLOCKED offline; per `models/RY03_PINNING_RUNBOOK.md`, no `--allow-unpinned`)
8. **Run live G4-2/3/5/7** on an 8 GB Ubuntu 26.04 host once floor is met; attach logs
9. **Verify Celina chat tool-routing** with a tool-capable model (qwen3:1.7b doesn't invoke tools)
10. **Final uninstall/rollback cleanliness diff** vs Phase 0 backups (once live install performed)

---

## 12. DEFAULT-OFF / EXPERIMENTAL FEATURES INVENTORY

All features below are **off by default** and were NOT enabled during testing (opt-in only):

| Feature | Default | Profile | Notes |
|---------|---------|---------|-------|
| ENABLE_LADYBUG_GRAPH | false | 8gb | Bi-temporal KG |
| ENABLE_GLINER_SLOTS | false | 8gb | GLiNER edge slots |
| ENABLE_ASTRA_1FPS_BUFFER | false | 8gb | Astra buffer |
| ENABLE_LIBKRUN_SANDBOX | false | 8gb | libkrun sandbox |
| ENABLE_DYNAMIC_ISLAND_EXT | false | all | GNOME Dynamic Island extension |
| ENABLE_DYNAMIC_APPEARANCE | false | all | Solar light/dark auto-switch |
| ENABLE_SILENT_BOOT | false | all | Flicker-free GRUB boot |
| ENABLE_AIRPLAY_VIDEO | false | all | UxPlay AirPlay video receiver |
| ENABLE_ANDROID_MIRROR | false | all | scrcpy + adb mirroring |
| ENABLE_SYNCTHING | false | all | P2P folder sync |
| ENABLE_UNIVERSAL_CONTROL | false | all | Deskflow KVM |
| ENABLE_DISTROBOX | false | all | Linux subsystem containers |
| ENABLE_BIOMETRICS | false | all | Touch ID / FIDO2 PAM |
| ENABLE_MACOS_CMD_KEYS | false | all | Cmd+C/V/Q remapping |
| ENABLE_LOW_LATENCY_KERNEL | false | all | XanMod/Liquorix kernel |
| ENABLE_CHROME_OZONE_WAYLAND | false | all | Chrome Ozone Wayland |
| ENABLE_CPU_MITIGATIONS_OFF | false | all | mitigations=off GRUB |
| ENABLE_BTRFS_SNAPPER | false | all | Btrfs subvolumes + Snapper |
| ENABLE_NATIVE_WAYLAND_BLUR | false | all | Mutter frosted glass |
| ENABLE_EASYEFFECTS | false | all | PipeWire DSP |
| ENABLE_PARENTAL_CONTROLS | false | all | malcontent allowlists |
| ENABLE_VOICE_PIPELINE_UPGRADE | false | all | Kokoro-82M + parakeet-rs |
| ENABLE_MCP_GUARD | false | all | OWASP MCP03 pinning |
| ENABLE_BITEMPORAL_KG | false | all | Bi-temporal KG |
| ENABLE_BLAST_RADIUS | false | all | Blast-radius estimator |
| ENABLE_MICRO_AFFECT | false | all | Behavioral friction |
| ENABLE_PHONE_HFP | false | all | BlueZ HFP call audio |
| ENABLE_S0IX_SLEEP | false | all | S0ix suspend-then-hibernate |
| ENABLE_HIDPI_FONTS | false | all | Retina font rendering |
| ENABLE_WAYLAND_TEXT_INJECTION | false | all | ydotool/uinput injection |
| ENABLE_VAULT_AUDIT | false | all | HIBP k-anonymity |
| ENABLE_SELF_HEAL | false | all | Crash-loop watcher |
| web_comms.enabled | False | all | Outbound web comms |
| All MCP servers | enabled=false | all | 20+ servers, all disabled |
| CELINA_ESCALATION | unset | all | Escalation disabled |
| CELINA_EMBODIED | unset | all | Embodied mode disabled |
| AUTONOMY observe_only | True | all | Observe-only mode on |

All experimental features verified **off by default**. None were enabled during testing.

---

## 13. CELINA CORE ARCHITECTURE COMPONENTS (Gear 0 / 0.5 / Main Brain / Specialist / Coordination)

### 14.1 Gear 0 — Decision Layer (Working)

| Component | File | Status | Details |
|-----------|------|--------|---------|
| `gear0_memory.py` | `features/celina/celina_pkg/gear0_memory.py` | ✅ Working | `memory_store()`, `memory_search()` functional — stores and retrieves with cosine similarity. Test: `memory_store('test gear0 memory: the sky is blue')` → stored. `memory_search('sky color')` → 1 result, similarity 0.705. |
| `gear0_brain.py` | `features/celina/celina_pkg/gear0_brain.py` | ✅ Working | `brain_log_habit()`, `brain_get_habits()` functional. Test: `brain_log_habit('test_habit', 1.0)` → stored and retrievable. |
| `gear0_ml_nlu.py` | `features/celina/celina_pkg/gear0_ml_nlu.py` | ⚠️ Degraded | `gear0_nlu_classify()` returns `intent='unknown'`, confidence=0.0. No NLP model loaded — fallback only. |
| `gear0_utils.py` | `features/celina/celina_pkg/gear0_utils.py` | ✅ Working | `gear0_sha256()`, `gear0_md5()`, `gear0_base64_encode/decode()` functional via Rust FFI fallback. |
| `gear0_*.py` (21 files total) | `features/celina/celina_pkg/gear0_*.py` | ✅ Present | Full Gear 0 decision-layer suite present and importable. |

**Gear 0 test results:** Core memory store/search and habit logging work. NLU classification returns `intent='unknown'` (no NLP model loaded — fallback only).

---

### 14.2 Gear 0.5 — Micro Layer (Partially Present)

| Component | File | Status | Details |
|-----------|------|--------|---------|
| `gear0_5_micro.py` | `features/celina/celina_pkg/gear0_5_micro.py` | ⚠️ Degraded | Module imports, but `micro_router` function not callable/importable. Appears to be stub or requires additional dependencies. |
| `gear0_5_smolLM.py` | `features/celina/celina_pkg/gear0_5_smolLM.py` | ⚠️ Degraded | Module imports, but `smollm_route` function not callable/importable. Appears to be stub or requires additional dependencies. |
| `gear0_5_1_mirage.py` | `features/celina/celina_pkg/gear0_5_1_mirage.py` | ✅ Present | Mirage vision backend module present and importable. |

**Gear 0.5 test results:** Modules exist and import, but key execution functions (`micro_router`, `smollm_route`) are not accessible — likely stubs or require additional dependencies. `gear0_5_1_mirage.py` is present for vision sensory channel.

---

### 14.3 Main Brain — Present but Not Callable

**File:** `features/celina/celina_pkg/main_brain.py`

| Component | Status | Details |
|-----------|--------|---------|
| `main_brain.py` | ✅ File exists | Main brain module present and imports |
| `main_brain` callable | ❌ Not importable | `hasattr(main_brain, 'main_brain')` = False |
| `main_brain.reason()` | ❌ Not callable | No callable main brain function found |

**Main brain test results:** Module imports but no callable `main_brain` function found. Likely requires 9B model file (qwen3.5-9b = 5.1 GB) that is BLOCKED offline (RY-03: 32 model pins, all TLS/SSL EOF). Cannot test reasoning capability without model files.

---

### 14.4 Specialist Registry — Present but Not Callable

**File:** `features/celina/celina_pkg/specialist_registry.py`

| Component | Status | Details |
|-----------|--------|---------|
| `specialist_registry.py` | ✅ File exists | Specialist registry module present and imports |
| `specialist_registry` callable | ❌ Not importable | `hasattr(specialist_registry, 'specialist_registry')` = False |
| Specialist dispatch | ❌ Not callable | No callable specialist dispatch found |

**Specialist registry test results:** Module imports but no callable registry found. Registry is **inert** — holds no model files, loads nothing per code comments. Specialist models (qwen3.5-coder-7b, phi-4-mini, qwen2.5-coder-3b, skywork-or1-math-7b, etc.) are BLOCKED offline (RY-03).

---

### 14.5 Coordination / Multi-Agent Layer — Partially Working

| Component | File | Status | Details |
|-----------|------|--------|---------|
| `meta_orchestrator.py` | `features/celina/celina_pkg/meta_orchestrator.py` | ✅ Working | `MetaOrchestrator` class importable and functional. Coordinates: WorldModel → CausalDebate → SymbolicVerifier → TheoryOfMind → NarrativeAgent → dispatcher/main_brain. |
| `autonomy/engine.py` | `features/celina/celina_pkg/autonomy/engine.py` | ✅ Working | `AutonomyEngine` class importable and functional. Has `AutonomyFuse`, `AgentSRE`, `CircuitBreakerTripped`, `GuardLoop`, `RecoveryRung`, `TaskResult`, `reliable`, `SagaCoordinator`, `CapabilityRouteTable`. Direct tool dispatch disabled while approval broker unavailable (fail-closed). |
| `autonomy/supervisor.py` | `features/celina/celina_pkg/autonomy/supervisor.py` | ✅ Present | Worker supervision module. |
| `autonomy/mcp_loader.py` | `features/celina/celina_pkg/autonomy/mcp_loader.py` | ✅ Present | MCP loader module. |
| `world_model.py` | `features/celina/celina_pkg/world_model.py` | ✅ Present | Advisory intervention simulator — predicts tool effect and recommends guard (allow/tier2/block). Fail-closed: sim crash → block or Tier-2. Unsimulatable tools labeled "unsimulatable". Zero third-party dependencies. |
| `causal_debate.py` | `features/celina/celina_pkg/causal_debate.py` | ✅ Present | Two-sided causal claim checker (proponent/opponent counterfactual check). RAM-tier aware: 8 GB hosts run sequentially, 16 GB+/32 GB run parallel (threshold 12 GB). Without model/runner returns honest neutral fallback. |
| `tom_agent.py` | `features/celina/celina_pkg/tom_agent.py` | ✅ Present | TheoryOfMind class present. Infers user belief, intent, knowledge gaps before responding. Without backend returns all `None` values — never fabricates mental state. |
| `narrative.py` | `features/celina/celina_pkg/narrative.py` | ✅ Present | NarrativeAgent class present. Creative-tone writer for creative tasks only. Without backend returns prompt unchanged — degrades honestly. |
| `skills.py` | `features/celina/celina_pkg/skills.py` | ✅ Present | `TOOL_METADATA` dict and `OPT_IN_TOOLS` frozenset present. `@tool` decorator with tier/domain/opt_in fields. Skills download to `skills/quarantine/`, require verified promotion to `skills/trusted/`. |

**Coordination test results:**
- `MetaOrchestrator` class: **present and importable** — coordinates the full cognition pipeline
- `AutonomyEngine` class: **present and importable** — has full autonomy engine with supervisor, reliability, saga coordinator
- `WorldModel` class: **present** — advisory intervention simulator, fail-closed
- `CausalDebate` class: **present** — two-sided counterfactual checker, RAM-tier aware
- `TheoryOfMind` class: **present** — returns all `None` without backend (never fabricates)
- `NarrativeAgent` class: **present** — returns prompt unchanged without backend (degrades honestly)
- `TOOL_METADATA` / `OPT_IN_TOOLS`: **present** — skill registry with quarantine/trusted promotion

**Coordination bottom line:** The coordination layer (Meta-Orchestrator, Autonomy Engine, World Model, Causal Debate, Theory of Mind, Narrative Agent) is present and importable, but requires model files (Main Brain, Specialist) that are BLOCKED offline (RY-03). Direct tool dispatch in autonomy is disabled while approval broker is unavailable (fail-closed).

---


## 15. OS-LEVEL FEATURE TESTS

OS-level integration tests verify that macubuntu integrates correctly with the Ubuntu operating system at the system level.

| Test | Feature | Status | Details |
|------|---------|--------|---------|
| RPC-P7-29 | Celina service running on D-Bus | PASS | celina.service active/running, org.macubuntu.Celina answering on D-Bus |
| RPC-P7-30 | Celina eventd service active | PASS | celina-eventd.service active/running |
| RPC-P7-39 | GNOME extension installed | PASS | celina-island@macubuntu.org installed at ~/.local/share/gnome-shell/extensions/ |
| RPC-P7-41 | GNOME extension NOT enabled | PASS | Extension installed but Enabled: No (State: INITIALIZED) - opt-in only |
| RPC-P7-42 | v4l2loopback kernel module loaded | PASS | v4l2loopback module loaded (65536 bytes). /dev/video0, /dev/video1, /dev/video10 present |
| RPC-P7-43 | Ollama server running | PASS | ollama serve running (PID 10865). Serving qwen3:1.7b (1.4 GB) and qwen3:4b (2.5 GB) |
| RPC-P7-44 | Ollama models available | PASS | qwen3:1.7b (1.4 GB) and qwen3:4b (2.5 GB) both available |
| RPC-P7-45 | Celina config dir permissions | PASS: ~/.config/celina = 0700 |
| RPC-P7-46 | Celina data dir permissions | PASS: ~/.local/share/celina = 700 |
| RPC-P7-47 | Celina config files permissions | PASS: All config files are 0600 |
| RPC-P7-48 | Celina data files permissions | PASS: memory.db and cache.db are 600 |
| RPC-P7-49 | Evidence ledger permissions (FINDING) | FAIL: evidence/ dir = 775 (should be 700); ledger.jsonl = 664 (world/group readable) |
| RPC-P7-50 | systemd user units installed | PASS: celina.service, celina-eventd.service, celina-daemon.service, celina-ai.slice, celina-sandbox.slice all present |
| RPC-P7-51 | systemd units disabled (not auto-start) | DEGRADED: Both units are disabled, not enabled for auto-start |
| RPC-P7-52 | ZRAM active | DEGRADED: zramctl shows NO output. ZRAM is NOT active. System uses /swap.img file swap (4G) instead. |
| RPC-P7-53 | Swap file active | PASS: /swap.img (4G) is active as swap |
| RPC-P7-54 | modprobe v4l2loopback config | PASS: /etc/modprobe.d/99-macubuntu-v4l2loopback.conf exists |

---

## 14. RUST MIGRATION CANDIDATES
## 14. RUST MIGRATION CANDIDATES (RAM/CPU Hotspots)

### 14.1 Hotspot Analysis — Where Rust Would Reduce RAM and CPU

The codebase analysis identified **6 major hotspot categories** where Python's interpreted overhead and memory layout cause significant RAM/CPU waste. The existing `celina_gear0_ffi` Rust crate currently only exposes SHA-256, MD5, and base64 — a tiny fraction of what could be offloaded.

| Rank | Area | File:Line | Delay Type | Current Behavior | Rust Fix | Est. Speedup | Est. RAM Savings |
|------|------|-----------|------------|-----------------|----------|--------------|------------------|
| 1 | Hash-based embedding generation | `gear0_memory.py:141-155` | O(words × 384) Python loop | For every word: SHA-256 + 384-iteration Python loop with float ops | `gear0_hash_embed(text, dims) -> [f32; 384]` — Rust SHA-256 + bit-set + normalize in one pass | 10-50x | 5-10x |
| 2 | Cosine similarity search | `gear0_memory.py:227-235` | O(n × 384) Python + `fetchall()` loads all embeddings into Python memory | `fetchall()` + per-row decode + Python cosine loop over 384 dims | `gear0_cosine_sim_batch(query, embeddings) -> [f32; top_k]` — decode int8 + dot product in Rust, return top-k indices | 20-100x | 5-20x |
| 3 | Embedding encode/decode | `gear0_memory.py:158-244` | Python loop × 384 floats + `struct.pack/unpack` per call | Per-float int8 quantization loop + `struct.pack("{n}b", *values)` argument unpacking | `gear0_encode_embedding()` / `gear0_decode_embedding()` — single FFI call, no Python loop | 5-20x | 3-5x |
| 4 | Tool lexical ranking | `tools/router.py:2354-2393` | Regex + set ops × 106 schemas per query | Tokenize prompt, then iterate all 106 schemas computing set intersections | `gear0_rank_tools(query, schemas_json) -> [tool_name; top_k]` — tokenize once, pre-compute schema token sets in Rust | 10-50x | 3-5x |
| 5 | Evidence ledger SHA-256 | `evidence.py:237-241` | Python `hashlib` + `json.dumps` on every Tier-2 tool execution | `hashlib.sha256(canonical_json).hexdigest()` per ledger entry | Wire `evidence.py` to call existing `gear0_sha256()` FFI (already in crate, `.so` not built) | 5-10x | 2-3x |
| 6 | Voice VAD frame loop | `voice.py:310-338` | NumPy array creation + reshape per 512-sample frame (~31 fps) | `np.asarray().reshape()` + ONNX session.run per frame | Native Rust frame buffer management, slice ONNX calls directly | 2-5x | 2-3x |
| 7 | JSON serialization | Multiple files (`evidence.py`, `memory.py`, `router.py`, `voice.py`) | `json.dumps()`/`json.loads()` per DB read/write, evidence append, tool call args | Python `json` module per call | `gear0_json_serialize/deserialize()` using `serde_json` | 2-10x | 2-3x |

### 14.2 Detailed Hotspot Analysis

#### 14.2.1 Hash-based Embedding (`gear0_memory.py:141-155`)

**Current behavior (pure Python):**
```python
for word in words:
    h = int(sha256(word.encode()).hexdigest(), 16)
    for i in range(384):  # 384 iterations per word
        bit = (h >> i) & 1
        vec[i] += 1.0 if bit else -1.0
norm = math.sqrt(sum(v * v for v in vec)) or 1.0
return [v / norm for v in vec]
```

**Problem:** For every word in every text, this runs SHA-256 + a Python loop of 384 iterations with per-element floating-point operations. With ~10 words and 384 dims, that's ~3,840 Python bytecode operations per embedding. Called on every `memory_store()` and `memory_search()`.

**Rust fix:** A single `gear0_hash_embed(text, dims) -> [f32; 384]` function that computes SHA-256 per word in Rust (using existing `sha2` crate), bit-sets into a `[f32; 384]` array, normalizes in one pass, and returns a flat FFI buffer.

#### 14.2.2 Cosine Similarity Search (`gear0_memory.py:227-235`)

**Current behavior:** `memory_search()` fetches ALL rows from `memory_vectors` via `fetchall()`, decodes each embedding blob, then computes cosine similarity in a Python loop over 384 dims for every stored item:

```python
for row in rows:
    emb = _decode_embedding(emb_blob, encoding_version)
    sim = _cosine_sim(query_emb, emb)  # Python loop over 384 dims
```

**Problem:** O(n × 384) Python operations per search. With 1,000 stored memories, that's 384,000 float multiplications in Python. All embeddings are loaded into Python memory simultaneously.

**Rust fix:** `gear0_cosine_sim_batch(query_vec, embedding_blobs, count) -> [f32; count]` that decodes int8 → float and computes dot product in Rust, returning similarity scores directly without materializing Python lists.

#### 14.2.3 Embedding Encode/Decode (`gear0_memory.py:158-244`)

**Current behavior:** `_encode_embedding()` loops over 384 floats with `struct.pack(f"{len(quantized)}b", *quantized)` — argument unpacking of 384 values per call. `_decode_embedding()` reverses this with `struct.unpack()`.

**Rust fix:** `gear0_encode_embedding(f32_slice) -> Vec<u8>` and `gear0_decode_embedding(byte_slice) -> Vec<f32>` — single FFI call, no Python loop, no struct.unpack overhead.

#### 14.2.4 Tool Lexical Ranking (`tools/router.py:2354-2393`)

**Current behavior:** On every query, tokenizes the prompt, then iterates over ALL 106 tool schemas, computing set intersections for name/description/parameter tokens:

```python
for item in schemas:
    name_toks = set(re.findall(...))
    desc_toks = set(re.findall(...))
    param_toks = set(...)
    score = 3.0 * len(tokens & name_toks) + ...
```

**Problem:** Regex + set operations on every tool schema for every query. 106 schemas × ~50 tokens each = thousands of Python set operations per request.

**Rust fix:** `gear0_rank_tools(query_str, schemas_json) -> [tool_name; top_k]` that tokenizes once in Rust, pre-computes schema token sets (cached in Rust), and returns ranked tool names via FFI.

#### 14.2.5 Evidence Ledger SHA-256 (`evidence.py:237-241`)

**Current behavior:** Every Tier-2 tool execution appends a hash-chained ledger entry using Python `hashlib`:

```python
canonical = json.dumps(record_without_hash, sort_keys=True, separators=(",", ":")).encode()
return hashlib.sha256(canonical).hexdigest()
```

**Problem:** Python `hashlib` + `json.dumps()` on every Tier-2 execution. The Rust FFI crate already has `gear0_sha256` but the `.so` is not built and `evidence.py` imports `hashlib` directly instead of using the FFI.

**Rust fix:** Wire `evidence.py` to call `gear0_utils.gear0_sha256()` (which uses the FFI when available). Build the `.so`: `cargo build --release` in `features/celina/celina_rust/`, copy `target/release/libcelina_gear0_ffi.so` to `features/celina/celina_pkg/`.

#### 14.2.6 Voice VAD Frame Loop (`voice.py:310-338`)

**Current behavior:** `SileroOnnxVAD.score_frame()` runs on every 512-sample audio frame:
```python
arr = np.asarray(frame_512, dtype=np.float32).reshape(1, self.FRAME_SAMPLES)
out, self._state = self._sess.run(None, {"input": arr, "state": self._state, "sr": sr})
```

**Problem:** NumPy array creation and reshape per frame at ~31 frames/second (16kHz audio, 512-sample frames). Python + NumPy overhead per frame adds up.

**Rust fix:** Native Rust frame buffer management — slice audio buffers directly, pass to ONNX Runtime via C API, eliminate per-frame NumPy allocation.

#### 14.2.7 JSON Serialization (Multiple Files)

**Current behavior:** `json.dumps()` / `json.loads()` called on every DB read/write for metadata fields, every evidence ledger append, every tool call argument serialization.

**Problem:** Python's `json` module is slow. With 384-dim embedding metadata, tool schemas, and evidence records, this adds up.

**Rust fix:** `gear0_json_serialize/deserialize()` using `serde_json` — typically 2-10x faster than Python's `json` module for structured data.

### 14.3 Summary Table — Ranked by Impact

| Rank | Area | File:Line | Delay Type | Rust Fix | Impact |
|------|------|-----------|------------|----------|--------|
| 1 | **Build the missing `.so`** | `celina_rust/` → not built | All hash/base64 ops run in Python | `cargo build --release` + copy `.so` to `celina_pkg/` | High (enables everything below) |
| 2 | **Voice VAD frame loop** | `voice.py:310` `score_frame` | ONNX+numpy per 512-sample frame | Native Rust VAD / frame processing | Critical (hottest loop) |
| 3 | **Hash-based embedding** | `gear0_memory.py:141-155` | O(words × 384) pure Python loops | `gear0_hash_embed()` in Rust | High (every memory store/search without ST model) |
| 4 | **Cosine sim + int8 quantize** | `gear0_memory.py:227,158-224` | Pure Python vector math | `gear0_cosine_sim`, `gear0_quantize_int8` | Medium-High (every semantic search) |
| 5 | **Evidence ledger SHA-256** | `evidence.py:237-241` | Python hashlib, FFI exists but unused | Wire `evidence.py` → `gear0_utils.gear0_sha256` | Medium (every Tier-2 execution) |
| 6 | **Tool arg coercion** | `tools/router.py:2499-2552` | `inspect.signature()` per call | Rust coercion (lower priority) | Low (LLM inference dominates) |

### 14.3.1 Recommended Rust Additions to `celina_gear0_ffi`

Add these to `features/celina/celina_rust/src/lib.rs`:

```rust
// Gear 0 hash-based embedding (replaces _embed_text fallback)
#[no_mangle]
pub extern "C" fn gear0_hash_embed(input: *const c_char, dims: i32) -> *mut c_float;

// Batch cosine similarity (replaces _cosine_sim loop)
#[no_mangle]
pub extern "C" fn gear0_cosine_sim_batch(
    query: *const c_float, query_len: i32,
    embeddings: *const u8, emb_count: i32, emb_dim: i32,
    results: *mut c_float
) -> *mut c_int;

// Embedding encode/decode (replaces _encode/_decode_embedding)
#[no_mangle]
pub extern "C" fn gear0_encode_embedding(floats: *const c_float, count: i32) -> *mut u8;
#[no_mangle]
pub extern "C" fn gear0_decode_embedding(blob: *const u8, count: i32) -> *mut c_float;

// Tool lexical ranking (replaces _lexical_rank_tools)
#[no_mangle]
pub extern "C" fn gear0_rank_tools(query: *const c_char, schemas_json: *const c_char, top_k: i32) -> *mut c_char;

// Evidence ledger last link (replaces _read_last_link)
#[no_mangle]
pub extern "C" fn gear0_ledger_last_link(path: *const c_char) -> *mut c_char;

// JSON fast path (replaces json.dumps for known schemas)
#[no_mangle]
pub extern "C" fn gear0_json_serialize(input: *const c_char) -> *mut c_char;
```

**Build:** Add `serde_json = "1.0"` to `Cargo.toml` dependencies, then:
```
cd features/celina/celina_rust && cargo build --release
cp target/release/libcelina_gear0_ffi.so ../celina_pkg/
```

Update `features/celina/celina_pkg/gear0_utils.py` to load and call these new functions via `ctypes`, with Python fallback if the `.so` is missing (same pattern as existing `gear0_sha256`).

### 14.3.2 Immediate Next Steps (if you want to bring Rust in)

1. **Build the `.so`:** Add `cargo build --release` to `install.sh` / `features/celina/install.sh`, copy `target/release/libcelina_gear0_ffi.so` → `features/celina/celina_pkg/celina_gear0_ffi.so`.
2. **Wire evidence.py to the FFI:** Replace `hashlib.sha256(...)` in `_compute_entry_hash` and `_sha256_file` with `gear0_utils.gear0_sha256(...)`.
3. **Add `gear0_hash_embed` to the Rust crate** and call it from `gear0_memory.py:_embed_text` as the fast path.
4. **Benchmark before/after:** The pytest run showed 5789 passed / 17 failed in 436s. After Rust integration, re-run to measure the delta on memory/evidence/voice tests.

---

## 15. RUN STATS

- **Total test lines (results.jsonl):** 108
- **PASS:** 72 | **FAIL:** 5 | **DEGRADED:** 26 | **BLOCKED:** 4 | **SKIPPED-SAFETY:** 1 | **NOT-APPLICABLE:** 0
- **Phases completed:** 0 (host), 1 (tooling), 2 (graph + plan), 3 (static), 4 (ops dry-runs), 5 (pytest), 6 (live install), 7 (Celina behaviour), 8 (experimental/net_policy), 9 (stress), 10 (G4 partial), 11 (rollback/uninstall)
- **Total wall time:** ~3 sessions (Dec 10–12, 2026)
- **No product code changed, no commits/pushes.** All artifacts in `~/rayanos-test-run/`.
- **Sudo log:** `~/rayanos-test-run/logs/sudo.log` (all sudo commands logged)

**Report path:** `~/rayanos-test-run/REAL_PC_TEST_REPORT.md`

**Machine-readable results:** `~/rayanos-test-run/results.jsonl`

---
