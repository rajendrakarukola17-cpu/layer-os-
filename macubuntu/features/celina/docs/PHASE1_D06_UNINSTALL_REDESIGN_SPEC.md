# Phase 1 — D-06 Uninstall Redesign Specification (2026-12-12)

**Status: IMPLEMENTED (2026-12-17, owner-approved).** Receipt-based removal is
live in `uninstall.sh` via `tools/uninstall_receipt_check.py`; the
`_snapshot_prune` retention decision took option A (`SNAPSHOT_MAX=50`, pruned
after each snapshot, plus `uninstall.sh --prune-snapshots`). The
`--purge-data` path is unchanged (already confirmation-gated). Non-receipted
user files are now preserved and reported, by design.

## Problem statement

Current `uninstall.sh` removes 41+ system paths across three `run sudo rm -f`
loops, `/etc/macubuntu` via `rm -rf`, 23 user files, and disables 29 service-loop
entries — **without ownership or content checks**. Dry-run echoes; live runs delete.
No inventory, no receipt consultation, no snapshot verification. A user-edited
file with the same name as an installer-placed file is destroyed silently.

## Design principle

**Ownership = installation receipt + content match, never filename, marker, or
byte-identity alone.** Remove a file only if a receipt attests macubuntu placed it
AND (for pre-existing files) the content matches what the installer shipped.
Everything else is preserved and reported, never deleted.

## Required changes to uninstall.sh

### Phase 1: Snapshot consultation (before any removal)

Before any `rm`, consult the newest retained snapshot manifest(s):

```bash
# In uninstall.sh, before any removal step:
SNAPSHOT_MANIFEST="/var/lib/macubuntu/snapshots/latest/manifest.json"
if [[ -f "$SNAPSHOT_MANIFEST" ]]; then
    # Parse manifest to determine which paths installer placed
    # and which pre-existed with what content
    python3 "$REPO_DIR/tools/uninstall_receipt_check.py" \
        --manifest "$SNAPSHOT_MANIFEST" \
        --report-only \
        --output /tmp/uninstall-receipt-report.json
fi
```

The receipt check script (`tools/uninstall_receipt_check.py`) reads the snapshot
manifest and classifies each target path:

| Classification | Condition | Action |
|---|---|---|
| `installer_created` | `existed:false` in manifest | May remove (installer placed it) |
| `installer_shipped` | `existed:true` + content hash matches current bytes | May remove (matches shipped state) |
| `user_modified` | `existed:true` + content hash differs | **Preserve and report** |
| `no_receipt` | Not in any manifest | **Preserve and report** |
| `package_owned` | Path owned by dpkg/flatpak | **Preserve** (leave to `apt purge`/`flatpak uninstall`) |

### Phase 2: Receipt-based removal

Replace each `run sudo rm -f "$rf"` loop with receipt-checked removal:

```bash
# Instead of: run sudo rm -f "/etc/sysctl.d/99-macubuntu-vm.conf"
# Use:
if receipt_allows_removal "/etc/sysctl.d/99-macubuntu-vm.conf"; then
    run sudo rm -f "/etc/sysctl.d/99-macubuntu-vm.conf"
else
    echo "  ⏭️  Preserved /etc/sysctl.d/99-macubuntu-vm.conf (no receipt / user-modified)"
fi
```

### Phase 3: Preserve-and-report

All non-receipted paths are listed in a preservation report at the end of uninstall:

```
=== UNINSTALL PRESERVATION REPORT ===
The following paths were NOT removed because no installer receipt attests
macubuntu placed them (or content diverged from shipped state):

  /etc/sysctl.d/99-custom.conf (user-modified since install)
  /home/user/.bashrc (no receipt)
  /opt/custom-tool (package-owned, leave to package manager)

These paths are safe to remove manually after review.
```

### Phase 4: Receipt retention fix

`_snapshot_prune` in `core/common.sh` (line 432) is dead code — never called.
Decide retention policy explicitly before receipts are load-bearing:

- **Option A (prune)**: Keep newest N snapshots, prune older. Risk: old receipts
  lost, uninstall can't verify older installs.
- **Option B (unbounded)**: Keep all snapshots. Risk: disk growth.
- **Recommended**: Option A with N=50 (about 2 years of monthly installs), plus
  a `--prune-snapshots` opt-in flag for disk-constrained systems.

## Files to change

1. `macubuntu/uninstall.sh` — Replace unconditional removal loops with receipt-checked
   removal, add preservation report
2. `macubuntu/tools/uninstall_receipt_check.py` — New script to classify paths by
   receipt status
3. `macubuntu/core/common.sh` — Fix `_snapshot_prune` retention decision
4. `macubuntu/tests/test_uninstall_receipt_check.py` — New tests for receipt checking
5. `macubuntu/tests/test_uninstall_preserve_report.py` — New tests for preservation report

## What stays unchanged (no code change needed)

- `--dry-run` mode: already echoes instead of deleting
- `--purge-data` mode: already confirmation-gated, preserves-by-default
- Service stopping/disabling: already uses `|| true`, best-effort
- GRUB/firewall/sysctl restoration: already best-effort with warnings

## Approval needed

- D-06 redesign approval (implementation of receipt-based removal)
- `_snapshot_prune` retention decision (prune vs unbounded)
- Receipt-based removal logic implementation + tests
