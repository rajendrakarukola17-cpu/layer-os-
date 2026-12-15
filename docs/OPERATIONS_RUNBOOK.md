# G15 — Operations & support runbook (2026-12-15)

**Status: initial runbook — release-specific support plan sign-off still
pending.** Commands below are the shipped entry points; every mutating
command has a `--dry-run` preview. Run everything as the desktop user,
never root (except the documented `sudo` steps inside the scripts).

## Diagnose (read-only)

```bash
cd macubuntu
./install.sh --doctor                 # top-16 failure modes, zero writes, fix commands printed
./ops/bin/preflight.sh --strict       # deploy gate A (host + repo + secrets)
./ops/bin/health_check.sh             # installed-feature probes + drift detection
./ops/bin/verify_layer.sh             # merge gate: syntax, shellcheck, registry, stubs, smoke
systemctl --user status celina.service celina-eventd.service
busctl --user call org.macubuntu.Celina /org/macubuntu/Celina org.macubuntu.Celina1 GetStatus
```

Logs/state: `~/.local/state/macubuntu/install.log`, `macubuntu/ops/logs/`,
`journalctl --user -u celina.service -u celina-eventd.service`.

## Safe mode

- Reflex-only answering (no model, no tools): `celina --tier 0 "<prompt>"`
- Dry-run any Tier-2 intent without effects: `celina --dry-run "<prompt>"`
- macOS-only profile without Celina: `./install.sh --dry-run --profile macos-only`
- If services misbehave: `systemctl --user stop celina.service celina-eventd.service`
  (read-only tools remain available via the CLI dry-run paths; Tier-2 stays denied)

## Rollback & uninstall (preview first, always)

```bash
./ops/bin/rollback.sh <feature> --dry-run   # ops-layer feature rollback preview
./ops/bin/rollback.sh <feature>             # apply (marker-driven, dependents first)
./uninstall.sh --dry-run                    # full preview, zero deletions
./uninstall.sh                              # removes units/drop-ins; keeps ~/.config/celina + ~/.local/share/celina
./uninstall.sh --purge-data                 # ONLY with backup: also deletes Celina data (asks YES)
```

Lean services installed by Stage 35 can be restored individually:
`sudo systemctl unmask --now apport.service` (or ModemManager / cups-browsed /
speech-dispatcher / brltty), `sudo systemctl enable --now fwupd-refresh.timer`.

## Backup before destructive operations

Export first (`celina-export` flow in README troubleshooting), verify the
evidence ledger (`celina evidence verify` — a tampered/deleted ledger
fails closed by design; investigate before resetting any anchor), then
proceed. Snapshot semantics: a snapshot is recoverable only after verifying
that specific snapshot exists, hash-matches, and restores safely.

## Known fail-closed behaviours (not bugs)

- `"Denied: trusted approval issuer unavailable."` — production Tier-2
  behaviour until the approval broker is deliberately wired and reviewed.
- `EvidenceIntegrityError` on startup — ledger tampering/deletion detected.
- Stage 34/49 (snap removal, mitigations-off) and other duplicate-of-Ubuntu
  features are **off by default**; enable per-feature with `ENABLE_X=true`.

## Escalation

No hosted support SLA exists for this Pre-release software. File issues
with: candidate SHA (`git rev-parse HEAD`), `--doctor` output,
`health_check.sh` output, and the relevant journal excerpt. Release
verdict remains **NOT RELEASE-VERIFIED — NO-GO** until G01–G16 evidence
and owner sign-off complete (see `docs/TEST_RESULTS.md`).
