# Phase 1 — trusted-action & direct-entry trace, runtime-ownership residuals, model-inventory reconciliation (2026-12-11)

**Status: analysis record. Phase 1 remains NO-GO (0/16 gates).**
Companion to `PHASE1_LINUX_BASELINE_EVIDENCE_20261211.md` §5.6–§5.7
(this document completes the per-site trace those sections
summarized, and supersedes their UNKNOWN counts where stated).

## 1. Method and limitations

- AST enumeration (2026-12-11 tree, `celina_pkg/**/*.py`):
  `subprocess.run/Popen/call/check_*`, `run_command(`, `execute_tool(`,
  `eval(` calls. **230 sites**: 118 `subprocess.run`, 26
  `subprocess.Popen`, 75 `run_command(`, 11 `execute_tool(` — in
  **144 enclosing functions across 70 files**. `shell=True` sites:
  **0**. Regex recount agrees on subprocess (144); regex
  `run_command(` = 76 vs AST 75 (one non-call textual occurrence);
  regex `eval(/exec(` hits are false positives (AST-whitelist math
  evaluator, forbidden-string list, docstrings) — no `eval()/exec()`
  calls exist.
- Per site: enclosing function, line(s), gate tokens **inside that
  function's body** (broker/approval, UID, dry-run, latch/confirm,
  sandbox, consent/confirm), and one-level static callers.
  Appendix A lists every function (all 230 sites by line).
- **Limitations (do not over-claim):** string-routed dispatch
  (tool-name tables, MCP `handle_tools_call`, plugin registries,
  D-Bus method names, systemd units, CLI subcommands) is only
  partially visible to static caller analysis — `callers=0` means
  "no static caller found", not "unreachable". Gate tokens in a
  body do not prove the gate fires on every path through it, and
  absence of tokens does not prove ungated (callers may gate).
  Cluster verdicts below were read from source for the named
  clusters; they are a trace, not a security audit sign-off.

## 2. Execution chokepoints

- **`command_runner.run_command`** (75 call sites): argv-list only
  (no shell), per-call timeout (default 5s), structured result,
  child env correlation. It performs **no authorization and no
  allowlist** — every caller's authorization is its own
  responsibility. Timeout kills the child (subprocess.run semantics).
- **Direct `subprocess.*`** (144 sites) bypasses that chokepoint
  (but uniformly argv-list form in this trace; 0 `shell=True`).
- **`execute_tool`** (11 sites in `celina_pkg`, all in router tiers):
  the approval-mediated tool path. All carry
  broker/dry-run/consent tokens in their enclosing functions.

Gate-token distribution over sites (enclosing body): broker/approval
present in 96 sites; no gate token in body for 111 sites in 79
functions (see clusters — most are read-only queries, lifecycle
subprocesses, or helpers whose callers gate). Token presence is a
triage signal only.

## 3. Cluster trace (entry → gate → inputs → residual risk)

### 3.1 Gated execution (fail-closed seams)
- `automation.py` input executors (21 gated sites): every
  `_exec_*`/type/click/scroll/drag path checks
  `_broker_owned_input_executor_available()` (def. automation.py:825;
  production default False → denied). Entry: computer-use/tools via
  broker seam. Inputs: coordinates/text from tools/router/reasoner —
  screen/OCR content is untrusted input to later clicks (prompt-
  injection surface, currently inert without broker). Helper sites
  (`capture_screenshot`, `_run_ocr_on_screen`, AT-SPI probe) carry no
  in-body token: entry via `tools/vision` / `computer_use`
  (upstream gated), inputs are local screen pixels/OCR text.
- `tools/*` (system/apps/media/shell/files/process/clipboard):
  functions carry broker/approval tokens (e.g. clipboard returns
  `_system_executor_denied()` without broker executor). Entry:
  `execute_tool` from router tiers only in static trace.
- `everyday_agents.dispatch_everyday_task` (8 sites) and
  `writing_tools`, `gear0_media`, `keychain_login` (secret-tool
  store/lookup with secret via stdin, argv fixed): broker tokens
  present. Inputs: user text slots (validated against intent
  schemas upstream in gear0_5 path).
- `router` zenity approval/privacy dialogs: the human gate itself;
  inputs are title/detail strings truncated (120/800 chars).
  Residual: local dialog spoofing is same-user trust; no timeout
  observed in trace (dialog waits for user).

### 3.2 D-Bus direct entry (`dbus_service._on_method_call`)
16 methods; caller UID resolved for every call and passed as
`caller_uid` to backend; `SetEdgeGlow`/`SetLiteMode` verify UID in
the handler, mutating methods (`SetFocusMode`, `Offload`,
`UndoLast`, `SubmitGoal`, `CancelTask`) rely on backend-side UID
verification (`verify_caller_uid` == `os.getuid()`). **No approval-
broker check in the handler**: same-UID local callers are the trust
boundary; `AskPrompt` reaches approval seams only downstream in
router/tools. Cross-UID evidence remains V12 (held).

### 3.3 Read-only local queries (fixed argv, timeouts, no in-body gate)
`continuity` (adb/flatpak/grdctl/tailscale/journalctl/idevice —
device names/status disclosed to local caller via router fast-intent;
`mount_ios_device` performs pairing-adjacent actions, entry via
status flow), `gear0_calendar` (khal/calcurse), `gear0_dual`
(`ollama list`), `gear0_hardware` (pactl/ip), `gear0_focus/iot`
(notify-send fixed strings; `mosquitto_pub` topic/payload from
device config + slot values — argv-list, no shell), `os_events`
status/systemd/secret-service probes (fixed `cmd` construction,
secret *status* only — no secret values read), `llm/server_args`
(lspci), `runtime/app_nap` (pw-dump), `shortcuts/triggers`
(nmcli/bluetoothctl/calendar `-c` fixed string), `learning`
(xssstate), `plugins/sniffer` sniff reads (window title/pid +
**clipboard contents via xsel/xclip into context** — privacy:
clipboard text enters plugin observation flow; entry `sniff()` via
plugin system).
Residuals: information disclosure is local-user bounded; calendar/
clipboard/window contents flowing into LLM context is a privacy
design question (Connect §5.11), not an execution flaw.

### 3.4 Generic command executors (concentrated risk)
- `plugins/os_shim._run(cmd)` (42 static callers incl. shutdown/
  reboot paths via `gear0_os_execute`): cmd built by os_shim mode
  tables; entry Gear 0 execution. Caller-side validation not fully
  traced per mode — **unresolved**.
- `self_heal.apply_pill`: pill lookup in fixed `PILLS` table, then
  `{unit}` substitution into argv elements (no shell). Watcher entry
  (`run_watcher` at module import, journalctl Popen): autonomous
  daemon context — who may trigger pills is the watcher loop itself.
- `mcp_proactive_observer._run_cmd(args)`: generic argv runner for
  observer queries + `celina-island --ask`.
- `artemis_bridge`: `bash <start_script>` Popen + `artemis server
  --profile <profile>` + `_run_via_cli(cmd)` (cwd + env profile);
  cmd/profile construction from bridge config/task — entry
  `run_task`; full argv provenance not traced (**unresolved**).
- `documents.open_document` (Popen xdg-open-style cmd, 0 static
  callers), `spotlight_index._handle_rofi_mode` (wl-copy stdin
  payload; `xdg-open <payload>`; `gnome-control-center <payload>`;
  `celina-island --ask <payload>` — payload is local UI selection/
  index entry: poisoned index entries could steer handlers).

### 3.5 MCP stdio servers (trust = spawning host/config)
`mcp_dbus_desktop`, `mcp_media_ondemand`, `mcp_proactive_observer`
(`handle_tools_call` entry from each `main()` stdio loop; inputs are
RPC arguments from the MCP host process — no broker/approval gate
in-body):
- `mcp_media_ondemand`: stable-diffusion binary with
  `--prompt <prompt>` etc. (prompt = RPC input; output path RPC
  input — path handling reviewed only at argv level here).
- `mcp_dbus_desktop._dbus_call(argv)` generic runner;
  **`_scx_set`: `["sudo","scxctl","set",scheduler]` — sudo
  invocation with unsanitized scheduler string (argv-list, but
  flag-injection via leading `-` not excluded in trace).**
  Highest-risk site in this inventory; entry is string-routed MCP
  tool call (0 static callers).
  **RESOLVED in `c636a51`:** scheduler must match
  `^[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}$` before any process runs
  (10 invalid-input tests refuse without invoking subprocess);
  valid names reach the same sudo argv. Residual: sudo itself
  remains (same-user MCP host trust assumption above).
- `mcp_client._ensure_started` spawns configured MCP servers
  (argv from MCP config; scrubbed env token present).

### 3.6 Model / verification subprocesses (lifecycle-gated, §4)
`llama_server.load` Popen (owned child; §4), `gear0_5_smolLM` CLI
(timeout → latch), `voice` worker/TTS spawns, `edge0_inference.start`,
`model_integrity._verify_signature` (openssl pkeyutl, fixed argv,
fds passed — verification only), `selfimprove` runners (L2 allowlist-
verified argv; L7 fixed git argv; eval workers fixed interpreter +
trusted module, `-P`-style isolation in wiring facade), `release_prepare.prepare`
(venv create + `pip install --require-hashes` from lockfile with
clean env — network installs are hash-gated by the lock; entry is
operator-invoked release tooling, 0 static callers).

### 3.7 Network-fetching / code-installing sites (supply-chain relevant)
- `ponytail_skill.install`: `git clone https://github.com/DietrichGebert/ponytail`
  (timeout 60) — fetches and installs third-party skill code.
  Static callers within `celina_pkg`: 0 (entry via tools/skill flow:
  `tools/router`, `tools/__init__` reference ponytail). Gate before
  install (e.g. `skilspector_tool.scan_and_gate` → `scan_skill`
  subprocess) not established for this path in this trace.
  **RESOLVED in `c636a51` by removal:** `install()` no longer
  fetches anything — it reports local availability only and fails
  closed with an explicit no-download message (Phase 1 Q12=C
  hold); unused subprocess/shutil imports removed. A future
  reviewed provisioning path would need pinning + scan-gate proof
  before re-enabling any fetch.
- `tools/apps._resolve_youtube_direct_watch_url`: `yt-dlp
  ytsearch1:<query>` (query = user text, argv element) — network
  metadata query, no code execution beyond yt-dlp itself.
- `release_prepare` pip (above) and Stage 70 optional pip (bash,
  installer side): hash/lock posture differs; see §3.8.

### 3.8 Installer bash (outside Python gates)
19 stage scripts + `core/common.sh` + `install.sh`/`uninstall.sh`:
~47 mutating-command lines by simple grep (apt/systemctl/cp/mv/rm/
chmod/flatpak/pip/curl class) — full count method in session report.
Authorization = root invocation itself; dry-run/refusal guards are
fixture-proven; live behavior is V1–V4 (held). `uninstall.sh`
preservation-safety remains the D-06 held redesign.

### 3.9 Writer-gate enrollment inventory (admission preparation)
`writer_gate` lease acquisition traced at: `dbus_service` daemon
loop (shared lease, fail-closed start), `os_events` daemon loop +
per-operation leases (spotlight/monitor paths), and the
`admission_gate_xproc` prototype (maintenance lease). **Not
enrolled:** `release_switch.activate()`, installer/cutover/export
paths, direct CLI/status calls, subprocess children that close
fds, older binaries, and every other direct DB writer in §3.3–3.5.
Confirming the lease therefore never proves quiescence (unchanged
from `PHASE1_WRITER_COORDINATION.md`); enrollment completion
remains BD-1/BD-2 work touching protected `config.py` (held).

## 4. Runtime ownership residuals (BD-5, updated)

Fixture-proven: owned start, latch, confirm-cleanup, retry blocks,
dispatch strict-identity gate + **post-chat response-model check**
(added 2026-12-11 in dispatch and gear05: mismatched `model` field
in the completion discards the answer as ordinary failure; absent
field tolerated for compatibility).
Still unproven / open:
- **Check-then-chat window narrowed, not closed:** identity is
  verified immediately before chat and again from the response, but
  a swapped endpoint between checks (or a lying endpoint asserting
  the right name) is undetectable without an authenticated channel
  or inherited-FD binding from the pinned server — mechanism
  selection is a named plan gap (evidence doc §5.12) needing the
  pinned binary (G07) + VM (BD-8).
- **Injected-runner seam:** production `escalate()` callers
  (router.py:4219, 4378) pass no `runner=` (verified); injection is
  test-only today. dispatch() docstring now states the runner
  contract explicitly. Any future production runner without
  confirm-or-latch semantics would bypass BD-5 — recorded as a
  completion-review item, not a live exposure.
- **Memory release:** child exit proven by `wait()` (subprocess
  paths); host/GPU release never measured. In-process workers:
  handle-drop (+close) only.
- **Concurrency:** fixed-port gear05 collisions fail safe; no
  cross-process single owner exists (latch file + port checks only).

## 5. Model-inventory reconciliation (exact)

`models/pins.proposed.json` — **32 rows, all `BLOCKED`,
`sha256: null`, `pinned_sha256_current: null`, license
`NOT VERIFIED`** (last changed `ef8cfa2`). Research
(`PHASE1_PINNING_RESEARCH.md`) categories mix rows and repos:

| Pin rows (# in file) | Research category |
|---|---|
| #5 qwen3.5-0.8b, #7 smollm2-135m, #8 lfm2.5-thinking, #16 qwen2.5-coder-3b, #23 lfm2.5-vl-3b, #27 granite-8b, #31 granite-3b (7) | Resolved with digest+size+revision (doc-only; pins file unchanged) |
| #18 llama-3.2-3b-sql (1) | Counted **twice** in the doc: repo resolved for the *general* instruct file; the *pinned SQL* file does not exist upstream |
| #2 tinybert, #24 yolo11n, #25 ecapa (3) | Filename not present upstream as pinned |
| #1,3,4,6,9,10,11,12,13,14,15,17,19,20,21,22,26,28,29,30,32 (21 rows / **20 repos** — Qwen3.5-9B has rows #11+#12) | Unresolved access failures (HTTP 401 unauthenticated, Dec 9 + rechecked sample Dec 11) |

7 + 1 + 3 + 21 = **32 rows**. The doc's "8 + 4 + 20" adds up only
by double-counting #18 and mixing repos with rows. Other catalogs
(separate authorities, not the pins file): `download_models.MANIFEST`
(**32 entries**, same pin set by construction — verify per-entry
alignment before any BD-6 wiring), `models/models.yaml` specialist
registry (**29 specialists** + main_brain), `gear05.WORKER_MODELS`
(**4** workers), `gear0_5_smolLM.SMOLLM_MODELS` (3 variants).
Filename corrections (case/`Q4_K_M` naming) required for most
resolved rows — pins as written would 404 (research doc §Notes).
No pin was changed by this reconciliation.

## Appendix A — per-function site index (all 230 sites)

Gate tokens = tokens found in the enclosing function body (triage
signal, §1). `callers=0` = no static caller found (string-routed
entry possible).

| File::function | Lines | Kinds | Gate tokens in body | Static callers (sample) |
|---|---|---|---|---|
| `api_actuators.py::_lookup_api_token` | 67 | run_command | — | 1: api_actuators.py:spotify_api_play@126 |
| `artemis_bridge.py::_run_via_cli` | 371 | subprocess.run | — | 1: artemis_bridge.py:run_task@283 |
| `artemis_bridge.py::start` | 105,115 | subprocess.Popen | — | 37: approval_broker_daemon.py:serve_forever@303; approval_broker_daemon.py:_ui_accept_loop@380 (+35 more) |
| `automation.py::_exec_drag` | 1853,1827,1834,1848,1841 | subprocess.run | broker_approval | 1: automation.py:drag_and_drop@2311 |
| `automation.py::_exec_hotkey` | 1904,1895 | subprocess.run | broker_approval | 5: automation.py:press_hotkey@2417; automation.py:_wayland_clipboard_paste@1989 (+3 more) |
| `automation.py::_exec_move_and_click` | 1732,1704,1721 | subprocess.run | broker_approval | 3: automation.py:click_position@2107; automation.py:click_on_text@2252 (+1 more) |
| `automation.py::_exec_scroll` | 1805,1787,1801,1780 | subprocess.run | broker_approval | 1: automation.py:scroll_screen@2283 |
| `automation.py::_exec_type` | 2055,2038,2057 | subprocess.run | broker_approval | 3: automation.py:type_text@2355; automation.py:type_keychain_secret_approved@2380 (+1 more) |
| `automation.py::_probe_atspi_bus_safe` | 384 | subprocess.run | — | 1: automation.py:_safe_get_atspi_desktop@413 |
| `automation.py::_run_ocr_on_screen` | 1458,1472 | subprocess.run | — | 3: automation.py:read_screen@1592; automation.py:find_text_on_screen@1633 (+1 more) |
| `automation.py::_wayland_clipboard_paste` | 1963,1950,1994,1996 | subprocess.run | broker_approval | 2: automation.py:_exec_type@2016; automation.py:_exec_type@2025 |
| `automation.py::capture_screenshot` | 1076,1083,1088,1111 | subprocess.run | — | 6: automation.py:capture_screenshot_b64_jpeg@1138; automation.py:_run_ocr_on_screen@1412 (+4 more) |
| `automation.py::capture_screenshot_b64_jpeg` | 1145 | subprocess.run | — | 1: computer_use.py:autonomous_gui_task@576 |
| `autonomy\engine.py::main` | 993 | subprocess.run | broker_approval | 32: __main__.py:<module>@49; approval_broker_daemon.py:<module>@744 (+30 more) |
| `autonomy\mcp_loader.py::start_server` | 1221 | subprocess.Popen | sandbox | 5: autonomy\mcp_loader.py:_http_rpc@1457; autonomy\mcp_loader.py:list_tools@1490 (+3 more) |
| `autonomy\reliability.py::_capture_git_head` | 435 | subprocess.run | — | 1: autonomy\reliability.py:advance_step@521 |
| `autonomy\self_healing.py::check_vainfo_display_ready` | 153 | subprocess.run | consent_confirm | 1: autonomy\self_healing.py:__init__@186 |
| `autonomy\self_healing.py::run_sandboxed_command` | 347 | subprocess.run | sandbox | 1: autonomy\self_healing.py:_execute_native@386 |
| `cli_bridge.py::run_typed_cli` | 138 | run_command | broker_approval | 1: router.py:ask@3592 |
| `code_sandbox.py::_systemd_run_available` | 47 | run_command | sandbox | 1: code_sandbox.py:code_sandbox@364 |
| `code_sandbox.py::code_sandbox` | 503,415,423,512,520,432 | run_command | broker_approval,sandbox | 0:  |
| `command_runner.py::run_command` | 76 | subprocess.run | — | 75: api_actuators.py:_lookup_api_token@67; cli_bridge.py:run_typed_cli@138 (+73 more) |
| `continuity.py::check_airplay_handshake_health` | 156 | run_command | — | 1: continuity.py:get_continuity_status@131 |
| `continuity.py::get_continuity_status` | 39,73,89,137 | run_command | — | 1: tools\router.py:handle_fast_intent@3150 |
| `continuity.py::get_ios_usb_status` | 367,374 | run_command | — | 2: continuity.py:get_continuity_status@103; continuity.py:mount_ios_device@399 |
| `continuity.py::launch_android_mirror` | 219 | subprocess.Popen | broker_approval | 0:  |
| `continuity.py::mount_ios_device` | 429,420 | run_command | broker_approval | 0:  |
| `continuity.py::start_ios_continuity_camera` | 461,505 | run_command,subprocess.Popen | broker_approval | 0:  |
| `continuity.py::start_ipad_sidecar_weylus` | 542,567,572 | run_command,subprocess.Popen | broker_approval | 0:  |
| `control.py::cmd_profile` | 218 | subprocess.run | dry_run | 0:  |
| `documents.py::convert_document` | 527 | subprocess.run | broker_approval | 0:  |
| `documents.py::open_document` | 180 | subprocess.Popen | — | 0:  |
| `edge0_inference.py::start` | 152 | subprocess.Popen | — | 37: approval_broker_daemon.py:serve_forever@303; approval_broker_daemon.py:_ui_accept_loop@380 (+35 more) |
| `everyday_agents.py::dispatch_everyday_task` | 1583,1452,1555,1599,1610,1621,1637,1650 | execute_tool,run_command | broker_approval,dry_run,consent_confirm | 3: everyday_trainer.py:_evaluate_case@378; everyday_trainer.py:_evaluate_case@387 (+1 more) |
| `everyday_agents.py::locate_files_smart` | 494,553 | run_command | broker_approval,dry_run | 2: everyday_agents.py:dispatch_everyday_task@1187; everyday_agents.py:dispatch_everyday_task@1180 |
| `everyday_agents.py::set_desktop_theme` | 679,688,710 | run_command | broker_approval,dry_run | 3: everyday_agents.py:dispatch_everyday_task@1388; everyday_agents.py:dispatch_everyday_task@1401 (+1 more) |
| `everyday_agents.py::set_dnd_mode` | 753 | run_command | broker_approval,dry_run | 2: everyday_agents.py:dispatch_everyday_task@1417; gear0_intent.py:handle_dnd@296 |
| `everyday_agents.py::set_night_light` | 728 | run_command | broker_approval,dry_run | 2: everyday_agents.py:dispatch_everyday_task@1409; gear0_intent.py:handle_night_light@320 |
| `everyday_trainer.py::upgrade_local_brain` | 553 | run_command | dry_run | 1: everyday_trainer.py:main@589 |
| `gear0_5_smolLM.py::generate` | 188 | subprocess.run | latch_confirm,consent_confirm | 3: gear0_5_smolLM.py:gear0_5_smolLM_generate@257; neural\npu_worker.py:_infer@207 (+1 more) |
| `gear0_calendar.py::calendar_next_event` | 30,41 | subprocess.run | — | 1: gear0_calendar.py:gear0_calendar_execute@134 |
| `gear0_calendar.py::calendar_today` | 89,99 | subprocess.run | — | 1: gear0_calendar.py:gear0_calendar_execute@138 |
| `gear0_contacts.py::handle_call` | 110 | subprocess.Popen | dry_run | 2: gear0_contacts.py:gear0_contacts_execute@195; gear0_graph.py:gear0_graph_execute@188 |
| `gear0_contacts.py::handle_email` | 158 | subprocess.Popen | dry_run | 1: gear0_contacts.py:gear0_contacts_execute@203 |
| `gear0_contacts.py::handle_text` | 133 | subprocess.Popen | dry_run | 2: gear0_contacts.py:gear0_contacts_execute@199; gear0_graph.py:gear0_graph_execute@192 |
| `gear0_dual.py::ollama_available` | 73 | subprocess.run | — | 3: gear0_dual.py:gear0_dual_execute@127; model_router.py:select_best_model@127 (+1 more) |
| `gear0_focus.py::_end_focus` | 59 | subprocess.run | — | 0:  |
| `gear0_focus.py::focus_start` | 44 | subprocess.run | — | 1: gear0_focus.py:gear0_focus_execute@135 |
| `gear0_hardware.py::hardware_mic_status` | 92 | subprocess.run | — | 1: gear0_hardware.py:gear0_hardware_execute@179 |
| `gear0_hardware.py::hardware_vpn_status` | 43 | subprocess.run | — | 1: gear0_hardware.py:gear0_hardware_execute@175 |
| `gear0_iot.py::iot_command` | 64 | subprocess.run | — | 2: gear0_iot.py:iot_lights_on@88; gear0_iot.py:iot_thermostat_set@93 |
| `gear0_media.py::_mpris_command` | 57 | subprocess.run | broker_approval | 4: gear0_media.py:media_play@72; gear0_media.py:media_pause@77 (+2 more) |
| `gear0_media.py::media_volume_down` | 122,130 | subprocess.run | broker_approval | 0:  |
| `gear0_media.py::media_volume_up` | 96,104 | subprocess.run | broker_approval | 0:  |
| `gear0_routines.py::_query_calendar` | 180,190 | subprocess.run | — | 1: gear0_routines.py:_query_step@165 |
| `ios_ancs.py::_emit_notification` | 593 | subprocess.Popen | — | 2: ios_ancs.py:handle_notification_source_bytes@640; ios_ancs.py:handle_data_source_bytes@652 |
| `island_ui.py::_read_clipboard_nonblocking` | 273 | subprocess.run | — | 1: island_ui.py:worker@1422 |
| `keychain_login.py::list_saved_services` | 74 | run_command | broker_approval,consent_confirm | 1: keychain_login.py:main@246 |
| `keychain_login.py::lookup_saved_login` | 47,58 | run_command | broker_approval,consent_confirm | 1: keychain_login.py:fill_saved_login@168 |
| `keychain_login.py::save_login_to_keyring` | 114 | subprocess.run | broker_approval | 1: keychain_login.py:main@265 |
| `landlock_policy.py::_probe_bwrap_runtime` | 441 | subprocess.run | sandbox | 1: landlock_policy.py:build_kernel_sandbox_cmd@508 |
| `landlock_policy.py::run_under_landlock` | 612 | subprocess.run | sandbox | 1: autonomy\self_healing.py:run_sandboxed_command@320 |
| `learning\self_improve.py::_idle_minutes` | 382 | subprocess.run | — | 3: learning\self_improve.py:should_run_sleep_consolidation@392; learning\self_improve.py:run_sleep_consolidation@431 (+1 more) |
| `llama_server.py::load` | 310 | subprocess.Popen | consent_confirm | 7: embeddings.py:try_load_sqlite_vec@207; gear0_ml_nlu.py:_load_spacy@103 (+5 more) |
| `llm\server_args.py::detect_gpu_via_lspci` | 32 | subprocess.run | — | 0:  |
| `macos_glue.py::set_mode` | 142 | subprocess.run | — | 3: island_ui.py:_cycle_focus_mode@901; macos_glue.py:evaluate_calendar_focus@180 (+1 more) |
| `mcp_client.py::_ensure_started` | 323 | subprocess.Popen | sandbox | 1: mcp_client.py:call@418 |
| `mcp_dbus_desktop.py::_dbus_call` | 129 | subprocess.run | — | 5: mcp_dbus_desktop.py:handle_tools_call@179; mcp_dbus_desktop.py:handle_tools_call@190 (+3 more) |
| `mcp_dbus_desktop.py::_scx_list` | 144 | subprocess.run | — | 0:  |
| `mcp_dbus_desktop.py::_scx_set` | 155 | subprocess.run | — | 0:  |
| `mcp_dbus_desktop.py::handle_tools_call` | 250,259 | subprocess.run | — | 3: mcp_dbus_desktop.py:main@309; mcp_media_ondemand.py:main@261 (+1 more) |
| `mcp_media_ondemand.py::handle_tools_call` | 150 | subprocess.run | — | 3: mcp_dbus_desktop.py:main@309; mcp_media_ondemand.py:main@261 (+1 more) |
| `mcp_proactive_observer.py::_run_cmd` | 76 | subprocess.run | — | 4: mcp_proactive_observer.py:_get_active_window@134; mcp_proactive_observer.py:_get_upcoming_events@142 (+2 more) |
| `mcp_proactive_observer.py::handle_tools_call` | 231 | subprocess.run | — | 3: mcp_dbus_desktop.py:main@309; mcp_media_ondemand.py:main@261 (+1 more) |
| `model_integrity.py::_verify_signature` | 75 | subprocess.run | — | 1: model_integrity.py:_signed_digests@121 |
| `os_events.py::__init__` | 153 | run_command | — | 13: connectors\github.py:__init__@175; connectors\gmail.py:__init__@120 (+11 more) |
| `os_events.py::diagnose_systemd_service` | 721 | run_command | consent_confirm | 0:  |
| `os_events.py::get_failed_user_services` | 685 | run_command | — | 2: os_events.py:diagnose_systemd_service@709; os_events.py:poll_once@612 |
| `os_events.py::get_secret_vault_status` | 893 | run_command | — | 0:  |
| `os_events.py::inspect_secret_service_lock_state` | 801 | run_command | — | 2: os_events.py:get_secret_vault_status@875; os_events.py:poll_once@613 |
| `os_events.py::manage_default_apps` | 946 | run_command | broker_approval | 0:  |
| `plugins\os_shim.py::_run` | 382 | subprocess.run | — | 42: os_events.py:set_mode@178; os_events.py:set_mode@208 (+40 more) |
| `plugins\os_shim.py::get_system_info` | 346,354,362 | subprocess.run | — | 1: plugins\os_shim.py:gear0_os_execute@524 |
| `plugins\self_heal.py::_execute_step` | 230 | subprocess.run | — | 1: plugins\self_heal.py:execute@281 |
| `plugins\sniffer_plugin.py::_sniff_linux` | 233,239,259,248,266 | subprocess.run | — | 1: plugins\sniffer_plugin.py:sniff@162 |
| `plugins\sniffer_plugin.py::_sniff_macos` | 305 | subprocess.run | consent_confirm | 1: plugins\sniffer_plugin.py:sniff@164 |
| `plugins\sniffer_plugin.py::_sniff_windows` | 346,359 | subprocess.run | consent_confirm | 1: plugins\sniffer_plugin.py:sniff@166 |
| `ponytail_skill.py::install` | 120 | subprocess.run | — | 0:  |
| `release_prepare.py::prepare` | 225,242,254,265 | subprocess.run | — | 0:  |
| `router.py::_run_cloud_agent` | 2081 | execute_tool | broker_approval,dry_run,consent_confirm | 1: router.py:_tier3_cloud@3364 |
| `router.py::_run_local_agent` | 2535 | execute_tool | broker_approval,dry_run,consent_confirm | 2: router.py:_tier1_local_fast@3279; router.py:_tier2_local_heavy@3319 |
| `router.py::_terminal_approval` | 4448 | subprocess.run | broker_approval | 0:  |
| `router.py::_terminal_privacy_consent` | 4482 | subprocess.run | consent_confirm | 0:  |
| `router.py::_tier0_dispatch` | 2896 | execute_tool | broker_approval,dry_run,consent_confirm | 1: router.py:ask@3896 |
| `runtime\app_nap.py::_has_active_audio_stream` | 88 | subprocess.run | — | 1: runtime\app_nap.py:freeze_idle_app@131 |
| `runtime\hw_governor.py::_set_scheduler_mode` | 189 | subprocess.run | — | 3: runtime\hw_governor.py:evaluate_and_act@149; runtime\hw_governor.py:evaluate_and_act@153 (+1 more) |
| `self_heal.py::apply_pill` | 176 | subprocess.run | — | 2: self_heal.py:run_watcher@249; self_heal.py:run_watcher@256 |
| `self_heal.py::run_watcher` | 213 | subprocess.Popen | — | 1: self_heal.py:<module>@279 |
| `selfimprove\l2\runner.py::_execute` | 43 | subprocess.run | — | 1: selfimprove\l3\cli.py:main@86 |
| `selfimprove\l7\_git_runner.py::_execute` | 68 | subprocess.run | — | 1: selfimprove\l3\cli.py:main@86 |
| `selfimprove\wiring\_eval_worker.py::_manifest_executor` | 50 | subprocess.run | — | 0:  |
| `selfimprove\wiring\eval_adapter.py::_run` | 90 | subprocess.run | — | 42: os_events.py:set_mode@178; os_events.py:set_mode@208 (+40 more) |
| `selfimprove\wiring\facade.py::evaluate` | 82 | subprocess.run | dry_run,consent_confirm | 9: autonomy\self_healing.py:_execute_native@413; l0_cache.py:_fast_integer_math@252 (+7 more) |
| `shortcuts\triggers.py::_read_wifi_ssid` | 216 | subprocess.run | — | 1: shortcuts\triggers.py:_watch_network@201 |
| `shortcuts\triggers.py::_watch_bluetooth` | 232 | subprocess.run | — | 1: shortcuts\triggers.py:start@80 |
| `shortcuts\triggers.py::_watch_calendar` | 307 | subprocess.run | — | 1: shortcuts\triggers.py:start@82 |
| `skilspector_tool.py::scan_skill` | 114 | subprocess.run | — | 1: skilspector_tool.py:scan_and_gate@190 |
| `spotlight_index.py::_handle_rofi_mode` | 875,878,886,896 | subprocess.Popen,subprocess.run | — | 1: spotlight_index.py:<module>@922 |
| `tools\apps.py::_resolve_youtube_direct_watch_url` | 615 | run_command | — | 1: tools\apps.py:_open_media_play@683 |
| `tools\apps.py::control_connectivity` | 345,362,341,360 | run_command | broker_approval | 3: everyday_agents.py:_quick_ip_and_network@663; everyday_agents.py:dispatch_everyday_task@1435 (+1 more) |
| `tools\clipboard.py::set_clipboard` | 56 | subprocess.run | broker_approval | 1: tools\files.py:compose_message@867 |
| `tools\files.py::close_application` | 829 | run_command | broker_approval,uid | 0:  |
| `tools\files.py::trash_file` | 798 | run_command | broker_approval | 0:  |
| `tools\media.py::control_media` | 191,184,193 | run_command | broker_approval | 11: everyday_agents.py:run_daily_routine@800; everyday_agents.py:dispatch_everyday_task@1257 (+9 more) |
| `tools\media.py::get_media_title` | 264 | subprocess.run | — | 0:  |
| `tools\process.py::launch_detached` | 123 | subprocess.Popen | broker_approval | 14: everyday_agents.py:dispatch_everyday_task@1165; everyday_agents.py:locate_files_smart@630 (+12 more) |
| `tools\process.py::run_capture` | 78 | subprocess.run | consent_confirm | 10: tools\apps.py:list_running_apps@847; tools\clipboard.py:get_clipboard@27 (+8 more) |
| `tools\router.py::_check_apt_package` | 3392 | run_command | — | 1: tools\router.py:handle_fast_install_intent@3448 |
| `tools\router.py::_search_flathub_app` | 3354 | run_command | — | 1: tools\router.py:handle_fast_install_intent@3446 |
| `tools\router.py::execute_tool` | 2925,2946 | execute_tool | broker_approval,consent_confirm | 11: everyday_agents.py:dispatch_everyday_task@1555; everyday_agents.py:dispatch_everyday_task@1599 (+9 more) |
| `tools\router.py::handle_fast_install_intent` | 3489,3528 | run_command | broker_approval,dry_run,consent_confirm | 2: everyday_trainer.py:_evaluate_case@383; router.py:_tier0_dispatch@2769 |
| `tools\router.py::handle_fast_intent` | 3176,3183,3190 | run_command | broker_approval,consent_confirm | 3: everyday_trainer.py:_evaluate_case@381; everyday_trainer.py:_evaluate_case@388 (+1 more) |
| `tools\shell.py::_can_use_bwrap` | 39 | subprocess.run | sandbox | 2: tools\shell.py:run_python_sandbox@266; tools\shell.py:run_shell_command@152 |
| `tools\shell.py::run_python_sandbox` | 334,381 | run_command | broker_approval,sandbox,consent_confirm | 1: learning\self_improve.py:run_python@51 |
| `tools\shell.py::run_shell_command` | 229,179 | run_command | broker_approval,sandbox,consent_confirm | 0:  |
| `tools\system.py::set_brightness` | 183 | run_command | broker_approval,consent_confirm | 10: everyday_agents.py:run_daily_routine@785; everyday_agents.py:run_daily_routine@801 (+8 more) |
| `tools\system.py::set_volume` | 116,135,123,142,155,162 | run_command | broker_approval | 17: everyday_agents.py:run_daily_routine@786; everyday_agents.py:run_daily_routine@802 (+15 more) |
| `tools\visual_intelligence.py::_capture_via_gnome_screenshot` | 74 | subprocess.run | uid | 1: tools\visual_intelligence.py:capture_portal_screenshot@45 |
| `tools\web_watch.py::_notify_island` | 171,184 | subprocess.run | — | 1: tools\web_watch.py:run_once@260 |
| `turbo_mode.py::_set_gnome_effects` | 96,103 | run_command | — | 2: turbo_mode.py:enable_turbo_mode@219; turbo_mode.py:disable_turbo_mode@264 |
| `voice.py::_default_runner` | 173 | subprocess.run | — | 0:  |
| `voice.py::_play_wav` | 713 | subprocess.Popen | — | 1: voice.py:_try_speak_svara@756 |
| `voice.py::_speak_segment` | 786,840,813 | subprocess.Popen | — | 1: voice.py:worker@907 |
| `voice.py::_try_speak_kokoro` | 675 | subprocess.Popen | — | 1: voice.py:_speak_segment@775 |
| `voice.py::record_system_audio` | 1465 | subprocess.Popen | — | 1: voice.py:transcribe_system_audio@1516 |
| `voice.py::resolve_default_monitor_source` | 1394 | subprocess.run | — | 1: voice.py:record_system_audio@1418 |
| `voice.py::transcribe` | 1291 | subprocess.Popen | — | 4: gear0_voice.py:transcribe@173; voice.py:transcribe_in_subprocess@1384 (+2 more) |
| `voice_backends.py::_speak_binary` | 461 | subprocess.run | — | 1: voice_backends.py:speak@452 |
| `voice_backends.py::_transcribe_binary` | 392 | subprocess.run | — | 1: voice_backends.py:transcribe@382 |
| `writing_tools.py::_capture_region_png` | 264,270,272 | run_command | — | 1: writing_tools.py:live_text_ocr_region@231 |
| `writing_tools.py::inject_text_via_ydotool` | 147 | subprocess.run | — | 1: writing_tools.py:writing_tool_transform@196 |
| `writing_tools.py::live_text_ocr_region` | 238 | run_command | — | 1: island_ui.py:_worker@913 |
| `writing_tools.py::read_wayland_selection` | 65 | run_command | — | 1: writing_tools.py:writing_tool_transform@174 |
| `writing_tools.py::write_wayland_clipboard` | 79,85 | subprocess.run | — | 2: writing_tools.py:writing_tool_transform@189; writing_tools.py:live_text_ocr_region@251 |

## Appendix B — unresolved items carried forward

1. ~~`_scx_set` sudo path validation/removal~~ **RESOLVED `c636a51`** (allowlist regex; full-suite log `full-scx-hardening.log` SHA-256 `7c549bb0aa77065a8c65a285be7c95d62d31ab714f4b2cfb90fdc691de71e351`, 6970 passed/17 skipped/0 failed on the exact tree).
2. ~~`ponytail_skill.install` fetch→scan-gate ordering proof, or disable~~ **RESOLVED by disablement `c636a51`** (fetcher removed; same full-suite evidence as item 1).
3. Generic executors (`os_shim._run`, `artemis_bridge`, `mcp _run_cmd`):
   per-caller argv provenance for remaining modes/tools.
   (**Partially resolved by §6; os_shim exhaustive pass in §7 —
   Windows PS-interpolation findings fixed in `b34b189`.**)
4. MCP stdio servers: RPC-input validation (paths, prompts, schedulers).
   (**Partially resolved by §6 below**: scx `c636a51`, media `12ce9fe`;
   dbus destination/interface inventory in §8 — allowlist *decision*
   remains owner-held.)
5. Endpoint-binding mechanism selection + GPU-memory criteria (plan gaps).
   (**Selection proposal recorded in §7; owner confirmation at BD-5
   completion review still required.**)
6. Injected-runner contract enforcement decision at BD-5 completion review.
7. Writer-gate enrollment for remaining writers (BD-1/BD-2, held).
   (**BD-1 mechanism implemented env-gated in `267f124` (§7);
   default-on/enablement and BD-2 remain held.**)

## 6. Deep-dive addendum: generic executors, MCP inputs, payload handlers (2026-12-11)

Second-pass source reads resolving Appendix B items 3–4 as far as
static trace allows (plus one code fix). Per-caller provenance:

- **`plugins/os_shim._run(cmd)`** — every caller is a shim method
  constructing a *fixed* argv table internally (sleep/shutdown/
  restart/lock/trash/clipboard/screenshot/notification/open are
  per-method constant argvs; `input=` only for clipboard write
  paths). Entry `gear0_os_execute`: destructive handlers
  (`sleep_computer`, `shutdown`, `restart`, `empty_trash`,
  `lock_screen`) are **refused outright** — with `dry_run=False`
  they return the ActionGate refusal text, with `dry_run=True`
  a simulation string; neither executes (fail-closed, albeit the
  dry_run naming inverts the usual meaning). Non-destructive
  handlers execute fixed argvs. Residual: `get_clipboard` reads
  clipboard contents into the return text (privacy, §3.3 class);
  per-mode argv tables were spot-read, not exhaustively diffed
  against each platform branch — item 3 remains **partially open**
  for exhaustive per-mode provenance.
- **`artemis_bridge`** — `run_task` is Tier-2 gated in-body
  (`request_bound_approval` + `verify_and_consume`, artemis_bridge.py
  ~235–255) before `_run_via_cli` builds
  `[uv run|artemis, run, instruction, --profile, profile,
  --device, serial]` (all argv elements, no shell; instruction/
  profile/serial are RPC/user inputs confined to single argv
  elements). `start()` spawns `bash <artemis_path>/start.sh` or
  `artemis server --profile` — `artemis_path` must be an existing
  operator-provisioned directory (no fetch in code); executing its
  `start.sh` trusts that local provisioning (supply note, §3.7
  class). No instantiations of `ArtemisBridge` were found elsewhere
  in `celina_pkg` (library entry; consumers external/tests).
- **`documents.open_document`** — guarded: target must resolve
  within home and exist; argv chosen by extension from fixed
  libreoffice/xdg-open table. Entry is string-routed tool dispatch
  (0 static callers); residual is the user's default handler for
  the file type (local trust).
- **`spotlight_index._handle_rofi_mode`** — payload is the rofi
  selection (local UI stdout): `wl-copy` (stdin), `xdg-open
  <payload>`, `gnome-control-center <payload>`,
  `celina-island --ask <payload>`. Inputs are local-user selections
  over the spotlight index; a poisoned index entry could steer
  xdg-open to an arbitrary handler/URL. Entry is operator-launched
  rofi mode (`__main__`). Recorded; no code change (same-user UI
  trust boundary, index integrity is the control point).
- **`self_heal.apply_pill`** — pill must exist in the fixed `PILLS`
  table; `{unit}` substitution into argv elements only (unit from
  watcher-observed systemd unit names in journal output — local
  trusted logs). `run_watcher` starts at module import (daemon
  context): any local code importing `self_heal` starts journal
  following — import-time side effect, noted.
- **MCP media (`mcp_media_ondemand`)** — output path was already
  server-generated (`~/Pictures/Celina/generated-<ts>.png`), binary
  never auto-downloaded. **RESOLVED in `12ce9fe`:** width/height/
  steps validated (non-numeric → structured error, no subprocess)
  and clamped ([64, tier cap], steps [1,150]). Full-suite log
  `full-media-hardening.log` SHA-256
  `596f0a73e89cb066c8fcf7afa7693ed862ae2a689def6c5f24ed805ac7971251`
  (6973 passed/17 skipped/0 failed on the exact tree).
- **MCP dbus desktop remaining inputs** — `dbus_call_method` /
  `dbus_set_property` destinations/interfaces/paths come from RPC
  arguments and reach `gdbus` argv; the spawning MCP host is the
  trust boundary (stdio process launched from local config).
  Destination/interface allowlisting is **not** present —
  recorded as residual item 4 remainder (same-user host trust;
  hardening would need an owner decision on which D-Bus surfaces
  the bridge may touch).

Appendix B status after this addendum: item 3 **partially
resolved** (os_shim/artemis/documents/self_heal provenance above;
exhaustive per-mode argv diff for os_shim platform branches
remains), item 4 **partially resolved** (scx `c636a51`, media
`12ce9fe`; dbus-method allowlist decision remains). Items 5–7
above are unaffected by this addendum.

## 7. Addendum: os_shim exhaustive provenance, BD-1 status, BD-5 criteria (2026-12-11)

- **`os_shim` exhaustive per-mode provenance (item 3 remainder):
  RESOLVED for `os_shim`.** Every platform branch was read
  (529-line file). `_run` is `shell=False`, `timeout=10` always.
  Linux/macOS/Windows argv tables per method are constant except:
  `open_file` path (must exist), `open_url` URL (see residual),
  clipboard text via stdin (Linux/macOS) or single-quote-doubled PS
  literal (Windows), notification title/body, screenshot output
  path. `empty_trash` on Linux moves items to a `pending/` dir via
  `shutil.move` (no unlink/`rm`). `gear0_os_execute` refuses
  destructive handlers unless `dry_run` (simulation string only).
  **Findings fixed in `b34b189`:** the two Windows PowerShell
  interpolation sites (toast XML text and `$bmp.Save("<path>")`)
  escaped XML/quotes but not PowerShell `$(...)` expansion or
  backtick — a title like `$(evil)` or a path with `"` broke out
  (demonstrated RED, fixed GREEN; full suite 6987 passed). The only
  in-tree caller passes fixed strings, so this was defense-in-depth
  for the shim API, not a reachable gear0-path exploit.
  **Residuals recorded:** macOS notification escapes `\\`/`"` but
  not newlines (non-target platform; no dynamic in-tree caller);
  `open_url()` has no scheme allowlist and no in-tree callers
  (gear dispatch never reaches it); `get_clipboard` returns
  clipboard contents (known privacy note, §3.3).
- **BD-1 writer enrollment (item 7): mechanism implemented.**
  `267f124` adds `admission_enrollment.py` + env-gated `config.py`
  hook (default OFF, fail-closed, single-entry protected-pin
  regen). When `CELINA_ADMISSION_ENROLL=1`, every process importing
  `config` registers/admits in the shared gate per effective root
  before writers run. Until an enablement decision (Q4, held),
  processes remain unenrolled by default — item 7 stays open for
  default-on/BD-2, but the enrollment *mechanism* gap is closed.
- **Item 5 proposal (BD-5 completion-review decision):** endpoint-
  to-child binding evidence = all of (a) owned `Popen` handle pid,
  (b) `/proc/<pid>/cmdline` contains the exact model path and
  `--port`, (c) the listening socket's inode maps back to that pid
  (`/proc/net/tcp` + `/proc/<pid>/fd`), (d) API `/models` strict
  identity (already implemented). GPU-memory criteria for V5:
  capture per-process GPU memory (vendor tool) before load, during
  chat, and after unload+settle; pass = returns to baseline band
  (record band at run time; no fixed number invented here).
  Selection + band need owner confirmation at completion review.
- **Item 4 remainder (MCP dbus allowlist):** still an owner
  decision. Hardening shape when approved: allowlist of
  destination+interface pairs the desktop bridge legitimately uses
  (inventory from `mcp_desktop` tools), deny-by-default otherwise;
  same-user stdio host remains the trust boundary until then.
- **Spotlight control point (recorded §6):** validate the selected
  payload before `xdg-open` (allow `file://` within home and
  `http(s)://`; refuse other schemes/handlers) at
  `spotlight_index._handle_rofi_mode` when hardening is approved;
  the index build path is the integrity control today.

## 8. Addendum: spotlight/open_url fixes + MCP dbus allowlist inventory (2026-12-11)

- **Spotlight payload validation: IMPLEMENTED `0e58e96`.**
  `_handle_rofi_mode` now refuses `open` payloads that are not absolute
  paths or http(s) URLs (`file://` only within home; control chars,
  leading-dash tokens, relative paths, other schemes refused) and
  `settings` payloads that are not known `SETTINGS_PANELS` panel ids.
  15 tests (RED first). The index build path remains the integrity
  control; this is now defense in depth at the spawn point.
- **`os_shim.open_url`: http(s)-only allowlist IMPLEMENTED `0e58e96`**
  (no in-tree callers; other schemes refused with `ShimResult(False)`).
- **MCP dbus desktop inventory (item 4 remainder — decision pending).**
  `_dbus_call` (`mcp_dbus_desktop.py:109-137`) builds
  `dbus-send --session|--system --dest=<d> <path> <interface>.<member>`
  with `shell=False`. Three generic passthrough tools take
  destination/path/interface/method entirely from RPC:
  `dbus_get_property`, `dbus_set_property`, `dbus_call_method` (no
  allowlist anywhere; server registered disabled/network-unshared).
  The only hardcoded tuples in-tree: `mpris_control` (session bus,
  destination RPC/default `org.mpris.MediaPlayer2.spotify`, path
  `/org/mpris/MediaPlayer2`, interface `org.mpris.MediaPlayer2.Player`,
  methods PlayPause/Next/Previous/Stop) and `notification_summarize`
  (`org.freedesktop.Notifications`, `GetInformation`; its `limit` arg
  is RPC-supplied and unclamped despite schema 1–50). No in-tree
  callers of the passthrough tools exist. **Proposed decision when
  approved:** allowlist = the two hardcoded surfaces above plus
  `org.freedesktop.DBus.Properties.Get/Set` only for enumerated
  destination/interface pairs the bridge legitimately needs;
  deny-by-default otherwise. Until then the spawning MCP host remains
  the trust boundary (same-user stdio process).
