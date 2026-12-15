# Phase 1 — Uninstall ownership audit: receipts, existing-loop risks, sandbox limits

Status: **audit only — D-06 v3 remains HELD and unapplied; this document
changes no code and was not committed pending approval.** It also formally
withdraws the v2/v3 wording that byte-identity (`cmp`) "proves ownership":
content equality with a shipped source proves only that the bytes match,
never who placed the file (a user can install identical content
independently). Filename and marker comments are likewise not ownership
proof. The strongest ownership evidence available is a contemporaneous
installation receipt (below) — and even that must be verified per
artifact before use (see §1A/§1B qualifications); it has retention limits.

## 1. Receipt systems that actually exist (verified in source)

### A. Installer snapshots (`core/common.sh` `snapshot_file`, lines 339–426)

- Per-run snapshot dir `$SNAPSHOT_ROOT/<run-id>/` (default
  `/var/lib/macubuntu/snapshots`, 0700) with `manifest.json`:
  `{id, created, files[]}` where each entry is either
  `{path, existed: false}` (pre-run absence) or
  `{path, existed: true, sha256, mode, uid, gid}` (pre-install bytes,
  copied byte-identical). **First entry per path wins** — the manifest
  records true pre-run state, never overwritten by later snapshots
  in the same run.
- Restore (`rollback_all`, lines 432–497): verifies each backup's
  SHA-256 before restoring, restores mode, removes `existed:false`
  files, and propagates failure honestly (rc≠0 ⇒ "FAILED", exit 3
  path in `install.sh`). **Snapshot recoverability is therefore
  potential, not assured:** for any specific path it holds only after
  verifying that (a) a snapshot covering the relevant run still
  exists, (b) its manifest entry and backup bytes hash-match, and
  (c) a restore of that snapshot has been demonstrated to complete —
  none of which may be assumed from the mechanism’s existence,
  particularly given the retention flaw below.
- **Coverage is partial by construction.** `snapshot_file` is called
  only from `write_root_file` (common.sh:845), `copy_root_file`
  (:868), and explicit stage sites (GRUB/fstab/drop-ins in stages
  35/49/50, `macubuntu-reconfigure`). It is **not** called by
  `write_user_file`/`copy_user_file`, plain `install`/`cp` in stages
  (e.g. Stage 30's renamed ydotool unit), `sed -i` edits (Stage 40
  Bluetooth), apt/flatpak installs (dpkg/flatpak own those receipts),
  or gsettings/dconf writes.
- **Retention flaw:** `_snapshot_prune` (keep newest `SNAPSHOT_MAX=20`)
  is defined but **never called anywhere** in the current tree
  (verified by grep: definition + one test env reference only).
  Snapshots therefore accumulate unbounded — receipts persist, but
  disk growth is real and stale receipts can outlive the installs
  they describe. The prune helper itself interpolates
  `$SNAPSHOT_ROOT` into a `sudo bash -c` string (operator-controlled
  env; noted, not exploitable by non-operators).
- **Restore weaknesses:** restore uses `shutil.copy2` (non-atomic;
  crash mid-copy leaves partial file, caught only by *next* run's
  hash check); manifest updates are read-modify-write via
  `open(mfile, "w")` with no fsync or atomic rename, so a crash
  mid-append can corrupt/truncate the manifest (rollback then fails
  closed at load) and power loss can drop the newest entries; snapshot capture reads mode/content/hash in separate
  steps (TOCTOU: a concurrent writer between `install` copy and the
  Python hash pass yields a manifest whose recorded SHA may not match
  the copied bytes → restore fails closed on mismatch, safe but
  lossy); symlinked sources are followed (content of target recorded;
  restore `copy2` writes *through* a destination symlink).

### B. Ops-layer markers (`ops/lib/common.sh`, `ops/bin/install_features.sh:367`)

- On successful feature install, a JSON marker
  `$OPS_STATE_DIR/<feature>.installed` records
  `{feature, installed_at, version, units[], apt[], flatpak[]}`.
  `ops/bin/rollback.sh` touches *only* marker-listed artifacts (plus
  a never-remove apt floor and dependent checks). **Provenance review
  (downgraded from "trustworthy proof"):** the marker is an installer
  *attestation*, not ownership proof, because:
  - `units[]` comes from the **registry declaration**
    (`reg_get .units[].name`), not from observed creation — a
    pre-existing same-name unit is claimed identically;
  - `apt[]` lists attempted installs; rollback's guards (dpkg-installed
    check, in-use-by-other-features, never-remove floor) limit blast
    radius but do not distinguish a package the user installed before
    RayanOS and that exactly one feature also lists;
  - protection is `mktemp` (0600) + atomic `mv` in a repo-tree
    directory (`ops/state` default) with **no signature/hash chain
    and no fsync** — integrity = same-uid writability of the repo
    tree, strictly weaker than the root-only snapshot store;
  - it does, however, distinguish *recorded* artifacts from guesses
    and fails safe on legacy plain-text markers (empty fields ⇒
    removes nothing via that path).
- Limits: markers cover units/apt/flatpak of ops features, **not**
  stage-copied `/etc` files, user units from stages, or config edits.

### C. Package receipts

dpkg (`.deb` units under `/usr/lib/systemd/...`, apt packages incl.
the `ydotool` package's system unit) and flatpak own their files.
Uninstall deleting package-owned paths bypasses the package manager's
receipts and conffile handling — removal belongs to `apt purge` /
`flatpak uninstall`, which `rollback.sh` already models.

## 2. Existing unconditional removal loop — audit (pre-v3 behavior)

`uninstall.sh` removes 41 paths across its three `run sudo rm -f`
loops (34 + 5 + 2 helper files; exact counts verified by script),
`/etc/macubuntu` via `rm -rf`, 23 user files in the autostart/launchers
loop, and disables 29 service-loop entries — **without ownership or
content checks** (dry-run echoes; live runs delete).
Grouped finding (creators verified in stage sources):

- **Snapshot-covered copies** (install snapshot taken; removal matches
  what install placed, original *potentially* recoverable via installer
  rollback after verifying that specific snapshot exists, hash-matches,
  and restores safely — *not* via uninstall): sysctl ×2, zram-generator, oomd/journald/
  resolved drop-ins, sleep.conf.d, ollama QoS drop-in, udev rules
  (io-scheduler/wifi/epp/battery/uinput), keyd confs, apparmor profile,
  scx_loader config + D-Bus policy, polkit rule. Risk if user edited
  these *after* install: edits are destroyed silently — no check.
- **Generated files** (write_root_file, snapshot-covered): scx_loader
  config, sleep/s0ix confs, llama-proxy (not in current loop).
- **Plain-`install` destinations** (no snapshot; removal destroys the
  only copy if the user had placed/edited their own): hw-probe unit,
  ram-change timer unit, stage-30 user unit (not currently removed —
  see §3), `.deb`-shipped units if ever targeted by path.
- **Package-owned paths**: none removed by exact path today except
  arguably `/etc/default/zramswap` (not currently in loop — v1/v2
  proposals to add it were correctly rejected).
- **User files** (`cp`/`install`/`write_user_file` destinations, no
  snapshot): autostart entries, wireplumber/pipewire confs, nautilus
  extension, `~/.local/bin/celina*` launchers. A user-modified or
  independently-created same-named file is deleted without check.
- **`rm -rf` trees**: `/etc/macubuntu` (macubuntu-owned dir; a symlink
  at that exact path is unlinked, not followed, by `rm -rf` without a
  trailing slash — bind-mount/substitution races are out of scope);
  the runtime-code call (`~/.local/share/celina/{app,venv,apple-research/venv}`
  plus `~/.cache/macubuntu_themes`, installer-owned; symlinks inside
  the tree are unlinked, not followed); and the `--purge-data` trees
  (`~/.config/celina`, `~/.local/share/celina`, `~/.local/state/celina`,
  `~/.cache/celina`, `~/.ai-env`), which are separately
  confirmation-gated and preserve-by-default ✓.

**Conclusion:** the existing uninstall is *not* preservation-safe by
the standard now being applied to D-06. Any "preservation-safe"
claim for uninstall requires the receipt-based redesign below across
the whole loop — a separate, larger decision than D-06.

## 3. Symlink and race risks (uninstall + snapshot/restore)

- `rm -f` on a symlink removes the link, not the target ✓. `rm -rf`
  on a symlinked dir *without* trailing slash also removes only the
  link (GNU rm) ✓; with a trailing slash or on bind mounts it
  descends — current uninstall paths have no trailing slashes ✓.
- Directory trees (`rm -rf "$HOME/.local/share/celina/app"` etc.):
  symlinks *inside* the tree are unlinked, not followed ✓; bind
  mounts inside the tree would be descended into (operator-environment
  risk, documented not solved).
- Check-then-delete races (any future cmp/receipt guard): between
  verification and `rm`, a same-uid (user paths) or root (system
  paths) writer can swap content. For root-owned `/etc` paths the
  only writers are root processes anyway (same trust domain as the
  uninstaller); for user-unit paths a same-uid swapper is within the
  session trust boundary. Dirfd-based deletion
  (`open(O_NOFOLLOW)`+`fstat`+`unlinkat`) is sometimes proposed for
  this; it does **not** by itself make deletion race-free —
  path-component swaps above the dirfd, mount/bind changes, and
  same-trust-boundary writers remain — so it is a design requiring
  further review, noted as future hardening, not present today.
- Live-service races: disable failures are ignored (`|| true`)
  throughout uninstall, so files can be removed under still-running
  services which may then recreate/rewrite them. Uninstall is
  best-effort sequencing, not a barrier — the admission gate (when
  wired) is the correct tool for quiescence, not uninstall checks.
- Snapshot capture/restore races: see §1A (separate stat/hash reads;
  non-atomic `copy2` restore; follow-symlink semantics).

## 4. What the v3 fixture sandbox does and does not isolate

Isolated in the replica execution: `HOME` → tmp, guarded `/etc` paths
→ `MACUBUNTU_UNINSTALL_ETC_ROOT` tmp tree, `sudo`/`systemctl`/
`gsettings`/`dconf` → logging shims (no real privileged execution),
Safari-revert python confined to sandbox HOME (`|| true` guarded).

**Not isolated / not proven by that run:**

- The pre-existing unconditional `rf` loops: in non-dry fixture runs
  they are neutralized *only* because `sudo` is stubbed — isolation
  by stub discipline, not by structure. A test-path mistake (PATH
  ordering, unstubbed helper) would reach real `/etc`.
- Read-only probes still consult the real host `/etc` and `/sys`
  (bluetooth/zramswap existence notes, GRUB-drop-in detection,
  `systemctl is-active` when unstubbed in dry-run contexts):
  results are host-dependent; no writes, but not hermetic.
- `mktemp` workdirs under real `/tmp` (installer runtime state),
  `python3` heredocs writing only sandbox HOME by construction.
- The replica is a *copy*: behavior matches for exercised paths, but
  packaging (`.deb`) destinations, real systemd interactions, and
  `/etc` contents of a real install are entirely unexercised.
- The seam itself (`MACUBUNTU_UNINSTALL_ETC_ROOT`): in production it
  defaults to `/etc`; nothing prevents an operator/env from pointing
  it elsewhere — acceptable for a test seam, but it must never grow
  into a general root-override surface.

## 5. Direction if D-06 is ever unheld (receipt-based, preserve-by-default)

Ownership = installation receipt + content match, never filename,
marker, or byte-identity alone:

1. Consult the newest retained snapshot manifest(s) and ops markers.
2. Remove a file only if a receipt *attests* macubuntu placed it
   (`existed:false` entry, or `existed:true` entry whose shipped
   content matches current bytes) **and** — for `existed:true` — the
   specific snapshot has been verified to exist, hash-match, and
   restore safely (uninstall itself never restores it; it says so).
   Even then, receipt + content match is attestation, not proof of
   ownership: manifests are unsigned records in a root-writable
   store, a pre-install snapshot proves pre-install state rather
   than what the installer subsequently wrote (post-install content
   is the shipped expectation, not an observation), and removing
   the installed replacement does **not** restore an overwritten
   original — restoration happens only through installer rollback
   against a verified snapshot.
3. Everything else — no receipt (pruned/never snapshotted/plain
   `install`), receipt but content diverged (user edits since
   install), package-owned, generated-without-source — is
   **preserved and reported**, never disabled/deleted.
4. User/system units handled under their own scopes (§4 of the v3
   presentation); package units left to dpkg.
5. Receipt retention fix required first: `_snapshot_prune` is
   currently dead code — decide retention (prune vs unbounded)
   explicitly before receipts are load-bearing for uninstall.

Until that redesign is approved and implemented, the correct
uninstall posture is the current one plus reporting — which is why
D-06 v3 stays held rather than applied.

