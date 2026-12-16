# VM evidence — live install / upgrade (2026-12-16)

**Host:** Ubuntu 26.04 (Resolute), kernel 7.0.0-48-generic, 8 GB RAM, VirtualBox,
GNOME 50.1 Wayland, systemd 259. CPU only (emulated VMSVGA / llvmpipe).
**Tree:** this checkout on `main` (fixes landed while the install ran:
`e48b78a`, `ba71e5a`, `941a9d7`).
**Mode:** `./install.sh --upgrade --profile default-8gb` (idempotent in-place
upgrade; preserves SQLite DBs, skills and secrets), run under a pty.

## What ran and what it proved

| Run | Stages | Result |
|---|---|---|
| full | 00 → 30 | passed (00, 10, 20, 25); run cancelled by a server restart mid-30 |
| `--from 45` | 45 → 61 | passed (45, 46, 49, 50, 55, 60, 61) |
| `--only 70,99` | 70, 99 | 70 failed (install lock held by running Celina services), 99 failed |
| `--only 70,99` (after stopping services) | 70, 99 | 70 passed; 99 failed on a stale slice |
| `--only 35,99` | 35, 99 | both passed — **VERIFICATION HEALTHY** |
| `--only 70` (services stopped, restarted after) | 70 | passed (Celina reinstalled, `qwen3:1.7b` pulled) |
| `--verify-models` | 99 | model digest verified; 1 required failure (stale slice) since fixed |
| `--only 35,99` (final) | 35, 99 | both passed — **VERIFICATION HEALTHY, 0 required failures, 3 optional warnings** |

**Stage 99 final summary:** `✅ macubuntu VERIFICATION HEALTHY
(profile=default-8gb | celina=true)`, required failures 0. The three optional
warnings are LUKS (not encrypted), iPad Sidecar (`weylus` absent) and
`vm.page_cluster` being unreadable.

**`./install.sh --doctor`:** 21 healthy, 7 warnings, 0 failures. The warnings
are environment facts (no TPM, no GPU VA-API, sched_ext inactive, no model
digest lock at the time, io_uring restricted, no Safe Sleep drop-in).

**Not one uninterrupted run:** no single `install.sh` invocation reached the
end with exit 0, because stage 70 needs the running Celina services stopped
(they hold `~/.local/share/celina/.install.lock`; the installer deliberately
does not stop services) and because session/tool restarts interrupted long
runs. Every stage has passed in `--upgrade` mode, and the final 35+99 run is
green.

## Live state after the runs

- **ZRAM:** `zram-size = ram` (8188 MiB, zstd, priority 100) active as swap;
  `systemd-zram-setup@zram0.service` active. Kernel-level test: a 6 GB
  allocation pushed ~2.0 GB into zram with ~4.2:1 measured compression
  (228.7 MB stored → 53.8 MB) and the system stayed healthy.
- **Ollama:** `0.40.22` installed (`/usr/local/bin/ollama`, system service
  active, CPU-only), `qwen3:1.7b` (1.4 GB) pulled; digest
  `sha256-3d0b790534fe4b79525fc3692950408dca41171676ed7e21db57af5c65ef6ab6`
  recorded in `~/.config/celina/model-digests.sha256` and verified by
  `--verify-models`.
- **Celina:** `celina.service` and `celina-eventd.service` active; D-Bus
  control plane reachable; Tier-2 `AskPrompt` denied fail-closed.
- **Apps:** `macubuntu-center` and `celina-shortcuts` installed as user
  launchers with desktop entries (both were un-launchable before their
  startup fixes).

## Defects found by this live run (all fixed in the tree)

1. `zram-size = 8188M` meant 8 PB to zram-generator 1.2.1 (bare = MiB, `M` =
   SI mega) → kernel ENOMEM, unit failed at boot (`e48b78a`).
2. zram-tools fallback wrote keys `zramswap` never reads (`e48b78a`).
3. Restarting the zram unit with active swap → EBUSY; needs swapoff + reset
   (`e48b78a`, `941a9d7`).
4. Stage 99 asserted profile sysctl values although stage 35 deploys the
   template verbatim when `ENABLE_VM_TUNING=false` (default) (`e48b78a`).
5. Stage 99 could not parse an expression `zram-size` (`e48b78a`).
6. Stage 70 could not resolve the RAM-tier slice profile (`e48b78a`), and
   `install -C` (compare, not no-clobber) let the static slice overwrite the
   profile-rendered one (`941a9d7`).
7. `ollama show` has no `digest:` line, and stage 99 parsed the digest lock in
   a different format than stage 70 wrote (`ba71e5a`).
8. `celina_pkg.tools` imported `defusedxml` at module scope, aborting stage 00
   on a host whose Celina requirements are not installed yet (`7bad195`).
9. macubuntu Center crashed at startup (5 defects) and Celina Shortcuts
   crashed at startup (2 GTK4 API misuse bugs) (`10828c1`, `ec223eb`).

## Not verified

- A single uninterrupted end-to-end run (see above).
- Post-reboot state (ZRAM generator re-run, GNOME extensions, Celina island):
  needs a guest reboot, which the owner controls via the hypervisor.
- GPU/VRAM behaviour (CPU-only VM).
- LUKS, TPM, Secure Boot variants.
