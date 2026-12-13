# Phase 2 — P2-05 trusted action path trace (read-only, revised 2026-12-10)

Status: **read-only trace, revised to replace blanket coverage claims
with per-path evidence.** No code changed, no services run, no
approvals exercised live, no tests executed for this trace. Method:
static reading of the named files/lines below plus a scripted
execution-site inventory. **Coverage is partial by construction:**
paths not listed under "Inspected" are UNKNOWN, not safe. A static
review can miss indirect, legacy, or dynamically-dispatched paths;
nothing here is a guarantee about untraced code.

## Exists vs wired vs exercised (keep these separate)

| Layer | Code exists? | Wired into callers today? | Exercised live in this trace? |
|---|---|---|---|
| Legacy in-process approval (`approval.py`, protected) | Yes | Yes — many callers (inventory below) | No execution; read only |
| Separate-process broker daemon (`approval_broker_daemon.py`) | Yes, substantial | **No client wired** (see below) | No |
| Broker state machine / transport / worker / host / coordinator / review / GTK view | Yes | Self-documented prototypes; production wiring not found in inspected files | No |
| `ApprovalAudit` hash-chained log; `evidence.py` ledger | Yes | Evidence recording called from inspected paths (e.g. `api_actuators`, `tools/router`) | No live exercise |
| `code_sandbox` sandboxing (bwrap/libkrun) | Yes | Yes, behind approval in inspected function | No |

Broker daemon specifics verified by reading its header/code:
POC-grade, default-off, shipped unit "NEVER installed by the
installer" (lines 1-9), SO_PEERCRED expected-UID on both channels
and sockets forced 0600 (36-37), UI secret read once from env then
cleared (38-42), grants one-use/argument-bound/session-bound (52-53),
audit-append failure fails closed (54-55), and by its own statement
"zero actions are registered, so everything denies" in the default
deployment (73-74) plus an explicit NOT-production-ready paragraph
(57-74). Against that, `approval_broker_available()` in
`approval.py:50-58` is hardcoded `False` with the comment "No broker
client is wired into this process yet"; grep finds exactly one
production caller (`tools/router.py:2854`). **Conclusion scoped to
what was inspected: broker boundary code exists and is detailed;
an integrated, live-tested trusted path does not exist in the
inspected tree.** That is a statement about wiring found/not found
by grep+reading, not proof no client exists anywhere (see UNKNOWN).

## Denial points verified in `approval.py` (protected)

- `_trusted_issuer_available()` (32-39) and
  `approval_broker_available()` (50-58): both literal `return False`,
  no environment read. In-code comments say tests monkeypatch these
  seams (36-37, 55-56).
- `request_bound_approval()` (550-608) returns denial when:
  `approval_cb is None` (565-566); callback raises (600-602);
  callback returns False (603-604); or, after a True callback,
  `_trusted_issuer_available()` is False (606-607). In the current
  tree the last branch is the operative one for any caller that
  passes a callback, because the function above never returns True.
- `ApprovalToken.verify_for()` (460-488) checks, in order:
  consumed (465) → monotonic expiry (467) → tool match (469) →
  canonical arguments hash (471-476) → trusted issuer (479-480) →
  HMAC issuer signature (483-487). Note the issuer check precedes
  the signature check, so today it is the blocker for any token
  reaching verification (short of the test/eval monkeypatches).
- `verify_and_consume_atomic()` (493-504): consume happens only on
  successful verification, under the per-token lock.
- `ApprovalEngine.request_sync()` (636-685): mints and stores a
  token keyed by arguments hash (653-660), pops it on refusal
  (672-683), and finally `return _trusted_issuer_available()`
  (684-685) — i.e. False in the current tree, after the callback.
- Direct `mint_approval_token` callers outside `approval.py`: none
  found by grep in `celina_pkg` (only 573 and 653 inside the module).
  Tokens are therefore reachable only via `request_bound_approval`
  or `ApprovalEngine` in the inspected tree.
- Issuer-key custody: broker mode (`CELINA_APPROVAL_BROKER_MODE`)
  forces `_issuer_key()` to None in the assistant process
  (61-75, 95-96); legacy mode uses env key or per-process random
  with the in-code warning that this alone gives "NO production
  protection" (78-92). Unsigned tokens cannot verify (486-487).

These are properties of the inspected functions. Whether every
mutating action is forced through them is a per-path question —
see Inspected vs UNKNOWN below. Mint/verify correctness in code
does not by itself prove no bypass exists elsewhere.

## Inspected paths: denial point and side effects around it

"Before denial" = effects of the inspected function before the
named denial return. Read-only probes/queries are listed because
they still occur (relevant to privacy/state), even though they do
not mutate host state in the ways noted.

1. **`tools/router.py:execute_tool` (2832-2865).** Denials before
   dispatch: Tier-2 + broker unavailable (2854-2857); then any tool
   that is Tier-2, not in `TIER1_AUTO_TOOLS`, in the approval map,
   `run_skill`/`autonomous_gui_task`, or risk != READ_ONLY
   (2858-2865). Before: canonical-args freeze + classification only
   (2843-2848, in-memory). Capability/bulkhead/evidence/dispatch
   all sit after the gates (2867+). Scoped conclusion: via this
   dispatcher, inspected Tier-2 names deny before handler
   execution. **Not covered:** code that calls tool implementations
   directly without `execute_tool` (reachability graph not traced).
2. **`code_sandbox.code_sandbox` python (343-407) and bash
   (460-500).** Denylist check (351-352) and
   `approval_cb is None` denial (354-355) precede
   `request_bound_approval` (379/472); verify (405/498) precedes
   temp-dir creation and script write (409-412 python; 508 bash
   bwrap branch) and any `run_command`. Before approval: length
   checks, `_systemd_run_available()`, `shutil.which("bwrap")`,
   `_libkrun_available()` probes at call sites (internals of the
   two availability helpers only partially read — treat as probes,
   not fully verified). The `CELINA_ALLOW_UNSANDBOXED_CODE=1`
   hatch (read at import, 143) is reachable only in branches after
   successful verify (424 python, 513 bash): unreachable in the
   current tree via this function because approval never succeeds
   without a monkeypatch, but it becomes live the moment wiring
   succeeds — must be stripped/refused in any production wiring.
3. **`automation.click_on_text` AT-SPI branch (2138-2198).**
   Before approval: active-window query, semantic-blueprint walk
   (AT-SPI queries), password-field refusal (2143-2144). Approval
   at 2157-2164, verify/consume 2167-2169, then node re-verification
   (2172-2180) — note the token is already consumed when a changed
   node aborts (safe direction: spent token, no action). Direct
   AT-SPI action (2190-2198) and broker-checked click (2201-2207)
   follow. Direct action is inside the approval branch here; the
   earlier blanket worry about an unapproved direct path does not
   apply to this inspected branch.
4. **`automation.click_on_text` OCR branch (2211-2259).** Screen
   capture + OCR (`_run_ocr_on_screen`, 2212) happens **before**
   approval (2231) — a privacy-relevant read whose temp-image
   handling was not traced (UNKNOWN). Approval, verify (2242),
   then window check `input_broker.check_allowed` (2246-2251)
   after consume, then click (2252-2258).
5. **`api_actuators` Spotify play (125-153).** Token lookup
   (125-129; store internals not traced) precedes approval.
   Denial at 148-150 performs an evidence-ledger write
   (`_record_api_evidence(..., "denied", ...)`) — a post-denial
   audit side effect. Verify failure (151-153) returns without
   an inspected evidence write. Network validation and requests
   occur only after verify (157-198 serves as the post-approval
   continuation; unreachable today without issuer wiring).
6. **`api_actuators.call_approved_webhook` (201-252).** Config
   gate (213), URL validation (219), dry-run (223) precede
   approval (240-246); payload hashing is in-memory (232-239);
   denial writes evidence (248). `net_policy.safe_request` is
   after verify (254+).
7. **D-Bus `ask_prompt` (`dbus_service.py:275-290`).** Caller-UID
   verification, emptiness/length checks, then
   `CelinaRouter.ask(..., approval_cb=None)` — Tier-2 tools deny
   inside the router path; Tier-1 auto read-only tools may execute
   without approval by design (per router gates above). No
   mutating effect seen before the router call in inspected lines.
8. **D-Bus surface beyond `ask_prompt` (sampled only).**
   `submit_goal` (293-312) writes a task graph to `tasks.db` after
   UID verification only — no argument-bound approval in the
   inspected lines. Earlier sampling also saw `undo_action`
   (272), `set_focus_mode`/`offload`/status methods (460-479).
   **The full D-Bus method surface is UNKNOWN territory:** sampled
   methods are UID-gated but not approval-bound, so any claim of
   the form "all entry points funnel through the denying gate" is
   false for this surface as inspected. Full enumeration is
   remaining work.
9. **`everyday_agents` (sampled functions + guards).** Mutating
   helpers guard with `_broker_owned_everyday_executor_available()`
   (138-140, literal False) returning `_everyday_denied()` before
   writes in inspected instances (168-169, 180-181, 216-217,
   246-247, 301-302, 444-445, 675-676, 724-725, 749-750, 776-777,
   889-890, 917-918). `dispatch_everyday_task` returns None unless
   `dry_run` (1013-1014); its `loginctl lock-session` exec (1452)
   is preceded by a dry-run return (1446-1450), making it
   unreachable under the function's current dry-run contract —
   dead-by-contract, fragile, and **not** approval-bound; flagged
   for the wiring review rather than counted as safe. Other
   branches (e.g. `locate_files_smart` exec sites 494/553) were
   not fully traced: UNKNOWN beyond the guard at 444.
10. **`tools/apps` sampled mutators.** `control_connectivity`
    denies non-`status` actions via
    `_broker_owned_system_executor_available()` (326-327; defined
    `tools/process.py:107-113`, literal False) before any
    `nmcli`/`bluetoothctl` mutation; `status` reads execute
    (340-344, 359-361). Same guard pattern inspected at nap/wake
    (212-213, 218-219), media open (672-673), URL open (735-736),
    app open (747-748). `launch_detached` (`tools/process.py:116-119`)
    likewise refuses before `Popen`. Functions beyond those sampled
    in this file remain UNKNOWN.
11. **Eval/simulated issuer seam
    (`selfimprove/wiring/_eval_worker.py:75-83`).** Installs
    `approval._trusted_issuer_available = lambda: True` inside the
    eval worker process; `_collect` also creates a 0700 workspace
    and chdirs (114-117). This is a real code path that makes
    approval succeed within that process. Whether production
    importers can reach it was **not** traced here (UNKNOWN);
    previous note that the wiring CLI is default-off/opt-in comes
    from that module's own docs, not re-verified in this revision.
    Tests monkeypatching the two availability seams are documented
    in `approval.py` itself (36-37, 55-56) and are test-scoped by
    construction of the test harness, not independently audited.

## Execution-site inventory (scripted count, this revision)

Counts over `celina_pkg/**/*.py` by regex (occurrences, including
definitions/comments where matched — treat as an inventory aid,
not a semantic census): `subprocess.(run|Popen|call|check_*)`
**144**, `run_command(` **76**, files containing either **70**,
`request_bound_approval(` **53**, `verify_and_consume` **64**.
Files with exec/run_command sites and zero
`request_bound_approval` occurrences in the same file include
(examples, not exhaustive): `tools/system.py` (mutating
`set_volume`/`set_brightness`/`route_app_audio` at 84-183),
`writing_tools.py`, `turbo_mode.py`, `tools/media.py`,
`mcp_dbus_desktop.py`, `plugins/sniffer_plugin.py` (8 sites),
`plugins/os_shim.py`, `shortcuts/triggers.py`, `voice.py` (9
subprocess sites incl. player/synth `Popen` at 675/713/786/813),
`voice_backends.py`, `gear0_calendar/contacts/media/focus/
hardware/routines` (mixed read/write unknown), `autonomy/*`,
`self_heal.py`, `spotlight_index.py`, `release_prepare.py`,
`edge0_inference.py`, `llama_server.py`, `router.py` (top-level;
distinct from `tools/router.py`), `runtime/*`,
`selfimprove/l2/runner.py`, `selfimprove/l7/_git_runner.py`,
`selfimprove/wiring/eval_adapter.py` + `facade.py`,
`everyday_trainer.py`, `skilspector_tool.py`, `ponytail_skill.py`,
`model_integrity.py`, `macos_glue.py`, `island_ui.py`,
`mcp_media_ondemand.py`, `mcp_proactive_observer.py`,
`learning/self_improve.py`, `control.py`, `tools/clipboard.py`,
`tools/visual_intelligence.py`, `tools/web_watch.py`,
`landlock_policy.py`.

**Status of every site/file above: UNKNOWN** — upstream gating
(router Tier classification, caller checks, read-only intent, or
live mutating bypass) was not traced per function. Presence in
this list is not evidence of a bypass; absence of approval calls
in the same file is not evidence of safety. Completing this list
function-by-function (including direct-call reachability that
skips `tools/router.execute_tool`) is required before any
coverage claim stronger than the Inspected table above.

## Replay / binding / cross-user — scoped restatement

- Token properties (argument hash, consumed/expiry/tool checks,
  issuer-then-signature order) are as read in `verify_for`
  (460-488) and `verify_and_consume_atomic` (493-504). TTL clamping
  5-300 s at mint (150) and request (571).
- Broker-daemon properties (SO_PEERCRED both channels, 0600
  sockets, per-session UI secret, session/connection-bound
  one-use grants, hash-chained audit with fail-closed append) are
  as documented/read in `approval_broker_daemon.py:1-74`. None of
  this was exercised live in this trace; "code exists" must not be
  read as "integration tested".
- Cross-user behavior of the legacy path is moot while it grants
  nothing in-tree; the monkeypatch seams (tests, eval worker) are
  the only inspected ways `_trusted_issuer_available()` returns
  True, both process-local.
- Audit: inspected denial paths write evidence in `api_actuators`
  (149, 248) and Tier-2-gated evidence recording exists in
  `tools/router` after its gates (2891-2902, reached only if gates
  pass). Completeness of audit coverage across paths is UNKNOWN.

## Remaining to a verified trusted path (P2-05 completion)

0. Finish the UNKNOWN inventory: per-function trace of all exec
   sites above, the full D-Bus surface, and direct-call
   reachability bypassing `execute_tool`. Until then, coverage
   claims must stay scoped to the Inspected table.
1. Wire assistant→broker client (flips `approval_broker_available`
   only behind reviewed launcher integration; Q3/Q4 held).
2. Register real actions in the daemon (replace zero-action
   default with reviewed allowlist; argument schemas bound
   end-to-end).
3. Prove the UI approval surface on a real desktop (D-04 island
   D-Bus policy gap first; GTK view is an unwired candidate).
4. Live drills against the daemon (VM plan V6/V12): replay,
   wrong-UID, wrong-args, expired, broker-down, UI-timeout —
   each must deny and audit.
5. Token delivery to executing services per
   `PHASE1_TOKEN_DELIVERY_DESIGN.md` (design approved,
   implementation held).
6. Production guards: refuse `CELINA_ALLOW_UNSANDBOXED_CODE=1`
   when wired; import-graph guard so the eval simulated-issuer
   seam (and test monkeypatches) cannot be reached by production
   paths; re-audit the everyday dry-run-contract dead code (1452).

Bottom line, scoped: **in the paths inspected above, Tier-2
execution denies at the named points because no trusted issuer or
broker client is wired in the inspected tree. Broker boundary
code exists as a standalone default-off prototype. Everything not
in the Inspected table is UNKNOWN and remains to be traced.**
