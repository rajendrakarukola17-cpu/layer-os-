# G08 — Runtime resource measurements (evidence inventory, 2026-12-15)

**Status: IN PROGRESS evidence — not a gate pass.** G08 still needs GPU
measurements on a real GPU host, PSI/swap time-series under load, and
supported-system (8/16/32 GB) measurements. This file records what was
measured on the test VM plus the code wiring it exposed.

## Test host

| Item | Value |
|---|---|
| Host | `ubuntu` VM (VirtualBox), kernel 7.0.0-48-generic |
| OS | Ubuntu 26.04 LTS, GNOME Shell 50.1 (Wayland), systemd 259 |
| RAM | 8,188 MB total; 6,615 MB used at measurement (Firefox + OpenCode + test suite resident); 1,572 MB available |
| Swap | none (`/proc/swaps` empty — this VM had a manual Celina install, Stage 35 ZRAM not yet applied; a real install deploys `zram-size = ram`) |
| PSI (`/proc/pressure/memory`) | `some avg10=0.00 avg60=0.00 avg300=0.00`; `full` identical (no current pressure; cumulative totals non-zero) |
| systemd-oomd | active; journal: "No swap; memory pressure usage will be degraded" |
| GPU | VMware SVGA II (`vmwgfx`, render node present); `glxinfo`: llvmpipe, `Accelerated: no`, no `svga_dri.so` in Mesa 26.0.3; `vulkaninfo`: only GPU0 = `llvmpipe (PHYSICAL_DEVICE_TYPE_CPU)` — **no hardware GPU device usable by Celina/llama.cpp in this VM; discrete-GPU evidence requires a real GPU host** |

## Per-unit memory (cgroup MemoryCurrent, `systemctl show`)

| Unit | State | MemoryCurrent |
|---|---|---|
| `celina.service` | active | 53.6 MB (MemoryHigh 128M / MemoryMax 512M) |
| `celina-eventd.service` | active | 56.1 MB (MemoryHigh 96M / MemoryMax 384M) |
| `snapd` | active | 88.8 MB — kept: Ubuntu's Firefox is a snap |
| `localsearch-3` (user) | active on this manual-install VM | 61.3 MB — masked by Stage 45 under the default lightweight search backend on a real install |
| `fwupd` | active | 14.2 MB |
| evolution trio (user) | active | ~19 MB total — kept (D-Bus activated by GNOME accounts) |
| `cups` + `cups-browsed` | active | 3.3 + 4.1 MB |
| `colord` | active | 6.7 MB — kept (D-Bus activated only when used) |
| `ModemManager` | active | 2.9 MB |
| `avahi-daemon` | active | 1.0 MB — kept (AirPlay/LocalSend mDNS) |

## Slice wiring fix (this session)

`celina-ai.slice` existed (Stage 35 installed it as a **system** slice and
recorded a manual `set-property` step), but the Celina **user** services
never referenced any slice, so the caps were not in effect (services ran
under `app.slice`; `celina-ai.slice` showed unset MemoryCurrent).

Fixed:

- `celina.service`, `celina-eventd.service`, `celina-daemon.service`
  templates now carry `Slice=celina-ai.slice`.
- `features/celina/install.sh` installs `celina-ai.slice` +
  `celina-sandbox.slice` into `~/.config/systemd/user/` (no-clobber, so a
  Stage-35 profile-scaled copy wins).
- Stage 35 renders the user slice with the same profile-scaled ceilings
  (`CELINA_SLICE_HIGH/MAX`, CPU/IO weights) as the system slice and drops
  the manual `set-property` step.

Live verification on this VM (2026-12-18, after a real install): the user
slice carries the 8 GB profile's ceilings — `MemoryHigh=3670016000` B
(3500 MiB), `MemoryMax=4404019200` B (4200 MiB), `MemorySwapMax=2 GiB` — and
`celina.service` + `celina-eventd.service` are placed under
`/user.slice/user-1000.slice/user@1000.service/celina.slice/celina-ai.slice/`.
Immediately after start: `memory.current` 60,407,808 B, `memory.peak`
75,145,216 B, swap current 0, `memory.events` `low=0 high=0 max=0 oom=0
oom_kill=0`. A service referencing a not-yet-installed slice also starts
(systemd synthesizes it), so ops-only installs degrade gracefully. This is a
short observation window, not a pressure soak: cap enforcement under load
remains **NOT VERIFIED**.

## celina-eventd 60-minute soak (2026-12-16, idle)

`tools/hardware-release-gate.sh --test soak --minutes 60 --interval 60`
(60 samples × 60 s) against `celina-eventd.service` (MainPID 3915,
`celina-ai.slice`; the unit's own MemoryHigh 96M / MemoryMax 384M, inside the
8 GB profile's 3500M/4200M slice):

| Metric | Measured | Threshold |
|---|---|---|
| MainPID / NRestarts | stable / 0 | unchanged |
| RSS linear-regression slope | **0.21 MB/h** | ≤ 2.0 MB/h |
| Peak RSS drift | 61,396 → 61,572 KB (**+0.29%**) | ≤ 10% |
| FD count | 13 base, 16 peak | ≤ base + 16 |
| D-Bus drops | 0 | 0 |
| Journal warning/error lines | 0 | 0 |
| cgroup MemoryPeak | 100,880,384 B (~96 MB) | within 384 MB |

Verdict: PASS for the idle soak. This is **not** a full G08 pass: it is one
VM descriptor, without concurrent model-load pressure, without ZRAM active,
without the 16/32 GB tiers, and without GPU/VRAM measurements. Archived as
`docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v14_eventd_soak.json`.

## ZRAM boot verification (2026-12-17, after a real guest reboot)

After the VM rebooted, `systemd-zram-setup@zram0.service` is **active
(exited)** and `/dev/zram0` is mounted as 8 GB zstd swap at priority 100
(`zram-size = ram`). This confirms the boot-time activation that the
earlier EBUSY/ENOMEM failures prevented, and that the stage-35 fixes
(bare-MiB size, reset-before-restart) hold across a real boot.

## macubuntu Center CPU (2026-12-17)

The pre-fix Center instance burned ~92% CPU continuously (double
animation on every page switch + the finish-page refresh recursion);
after the fixes a fresh instance measures **0.0-0.1% steady-state CPU**.
GNOME Shell itself remains at ~55-140% on this VM because llvmpipe
composites every frame in software (no extension was responsible; the
baseline with all extensions disabled is ~57%). Animations disabled via
`org.gnome.desktop.interface enable-animations=false` (reversible).

## Still needed for G08 PASS

- GPU memory-release / VRAM measurements on a discrete-GPU host (V5/V9/V14)
- PSI + swap time-series under sustained load (60-min soak, G4-4 criteria) with model-load pressure and ZRAM applied
- Measurements on each supported tier (8/16/32 GB) with the ZRAM profile applied
