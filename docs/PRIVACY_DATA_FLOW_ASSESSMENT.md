# G09 — Privacy & data lifecycle assessment (traced inventory, 2026-12-15)

**Status: traced inventory — the complete reviewed data-flow assessment
required for G09 PASS is still pending independent review.** Every claim
below is traced to code/config on this checkout; runtime behavior was
verified live where marked.

## Data stores (all under $HOME, 0700 dirs / 0600 files)

| Store | Path | Contents | Verified |
|---|---|---|---|
| Memory DB | `~/.local/share/celina/memory.db` | SQLite conversation/memory (FTS5) | Present (233 KB) |
| Token cache | `~/.local/share/celina/cache.db` (+ WAL) | L0/L1 cache | Present |
| Traces | `~/.local/share/celina/traces.db`, `telemetry/` | Request traces/telemetry (local only) | Present |
| Spotlight index | `~/.local/share/celina/spotlight_index.db` | Local file/app index | Present (1.5 MB) |
| Event streams | `events.jsonl`, `live_os_events.json` | OS event bus state | Present |
| Evidence ledger | `~/.local/share/celina/evidence/ledger.jsonl` + anchors in `~/.config/celina/evidence_anchors/` | Hash-chained audit log; tamper/deletion fails closed (`EvidenceIntegrityError`) | `evidence_chain_ok=true` live via D-Bus `GetStatus` |
| Config/secrets | `~/.config/celina/` (`env`, `neural-schema.json`, `mcp-servers.json`, `iot-allowlist.json`) | Desktop keyring preferred over plaintext files | Present, JSON valid |
| Backups/checkpoints | `~/.local/share/celina/backups/`, `checkpoints/` | Snapshots (HMAC-signed manifests in backup validation) | Dirs present |

Sensitive paths excluded from tools by policy: `~/.ssh`, `~/.aws`,
`~/.gnupg`, `~/.netrc`, vault, and `never_exposed_paths` in the capability
manifest; symlinks/traversal targeting them are blocked.

## Outbound flows (verified defaults)

| Flow | Default | Enforcement |
|---|---|---|
| Web comms (`fetch_webpage`, `web_search`, weather, news, …) | **Off** (`web_comms.enabled=false`, `allowed_hosts=[]`) | `config.is_web_comms_enabled()` gate + `net_policy.py`: HTTPS-only, no embedded credentials, DNS-resolved IP denylist (loopback/link-local/private/reserved/metadata/CGNAT), redirect revalidation, size/timeout/content-type caps. Fixture-proven (`test_offline_guard`, `test_pass2b_hardening`) |
| Cloud LLM escalation | **Off** (`CELINA_ESCALATION=none`; Tier-3 opt-in only) | API keys via GNOME Keyring (libsecret, `org.macubuntu.celina.apikey` schema) — never plaintext on disk by design (`apps/macubuntu-center/backend.py`) |
| MCP servers (20) | **All disabled** | SHA-256 integrity pins; bwrap/docker/loopback sandboxes; `n8n` additionally requires `web_comms=true` + net allowlist (`test_mcp_*` pass) |
| Tier-2 actuation (writes, shell, messaging, webhooks, GUI) | **Denied** (no trusted issuer; broker default-off, zero registered actions) | Fail-closed verified live: `AskPrompt` returns no-match/denied behavior with no broker; unit/red-team suites 37/37 |
| Connectors (GitHub/Gmail/Slack/Notion/Linear) | Gated | Outbound calls blocked unless `web_comms` enabled (`test_pass2b_hardening`) |
| IoT webhooks | Deny-by-default | Explicit 0600 allowlist file required (`iot-allowlist.json` currently empty hosts) |

## Live privacy indicators (this VM)

D-Bus `GetPrivacyState` → `{"cam": false, "mic": false, "screen": false, "ok": true}`.
The Dynamic Island UI surfaces the same indicators; OS event daemon
publishes `live_os_events.json` consumed by the island badge monitor.

## Gaps before G09 PASS

- Independent reviewer sign-off on this assessment (this doc is a traced
  inventory, authored from code + live probes, not a review)
- V11 orchestrator-mode data-flow verification with real models (P2)
- Telemetry retention/purge policy confirmation against `telemetry/` store
  contents on a long-lived install (only fresh-install residue observed here)
- Data-flow check of the macubuntu Center GUI keyring vault on a live
  desktop session (code-traced here; GUI run not performed in this VM session)
