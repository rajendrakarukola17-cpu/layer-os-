# G4 software-path evidence on Ubuntu 26.04 (WSL2), 2026-12-17

**Status: software path PASSED; hardware/desktop parts of G4 remain `NOT VERIFIED`.**
This is not a hardware verification. It is the G4 checklist executed as far as a
headless Ubuntu 26.04 LTS environment allows.

## Environment

| Item | Value |
|---|---|
| OS | Ubuntu 26.04.1 LTS (resolute), fresh disposable WSL2 distro (unregistered after the run) |
| Kernel | 6.18.58.1-microsoft-standard-WSL2 |
| Init | systemd (PID 1), WSLg present, GDM running |
| RAM | 11,962 MiB (above the 8 GB floor; not an exact 8192 MiB cap) |
| Python | 3.14.4 (CI targets 3.12) |
| Commit | `9fd817e` (`origin/main` at run time) |
| Repo location | `/home/owner/rayanos` (ext4, LF endings) |

## What was run (in order)

1. `./install.sh --fail-fast --profile default-8gb` - all 19 stages completed.
2. Environment prerequisites that a real desktop login provides automatically:
   - `loginctl enable-linger owner` (starts the user systemd manager),
   - `systemctl start systemd-zram-setup@zram0.service` (zram swap),
   - Ollama installed via its official installer (the verify stage treats it as required for the Celina profile).
3. `./install.sh --verify` -> **`VERIFICATION HEALTHY (profile=default-8gb | celina=true)`, Required failures: 0** (`verify3.log`).
4. Reboot persistence (`wsl --terminate` + restart): `celina.service` and `ollama` return active; `celina-eventd.service` is bound to `graphical-session.target` and cannot auto-start without a real GNOME login (it runs fine when started manually).
5. `./ops/bin/rollback.sh --all --dry-run` -> 0 writes (`rollback-dry.log`), then `--all --yes` -> completed (`rollback-live.log`); user data preserved.
6. `./uninstall.sh --dry-run` (`uninstall-dry.log`), live uninstall (`uninstall-live.log`) - units removed, `~/.config/celina` and `~/.local/share/celina` preserved.
7. `./uninstall.sh --purge-data` - correctly refused without a TTY/confirmation; `--purge-data --yes` removed all Celina state dirs (`uninstall-purge2.log`).
8. After restart: 0 active `celina*` system or user units, 0 Celina unit files left.

## Mapping to the G4 checklist

| Step | Result here | Note |
|---|---|---|
| G4-1 install + doctor + verify_layer | **PASS (software path)** | install + verify healthy; `verify_layer.sh` not separately run in this pass |
| G4-2 reboot persistence | PARTIAL | system units + `celina.service` persist; `celina-eventd` needs a graphical login |
| G4-3 llama-server lifecycle | NOT RUN | needs a pinned model file (RY-03) |
| G4-4 memory pressure | NOT RUN | needs models + a desktop session |
| G4-5 voice E2E | NOT RUN | needs audio hardware |
| G4-6 cross-UID D-Bus | NOT RUN here | PARTIAL PASS already recorded on a real PC (`docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/`) |
| G4-7 partial install + rollback | **PASS (software path)** | rollback dry-run 0 writes; live rollback clean |
| G4-8 uninstall + purge | **PASS (software path)** | data preserved, purge with --yes, 0 residuals |

Still requiring real hardware/desktop: GNOME 46-49 live card, live foreign-UID D-Bus rejection with the island extension, live systemd socket activation of the approval broker, llama/voice/memory-pressure steps, and an exact 8 GB VM cap.

## Follow-up: P1-9 broker socket activation (same distro, same day)

`macubuntu/tools/broker-socket-activation-test.sh` was run live against this
Ubuntu 26.04 install and passed **12/12** (`p1-9-broker-socket-activation.log`):

- `celina-approval-broker.socket` active with both AF_UNIX sockets mode `0600`;
- the service is NOT started before the first connection;
- the first client connection activates it (LISTEN_FDS adopted) and `health` replies `ok`;
- a request with zero registered actions is denied fail-closed;
- `revoke_all` is refused on the command channel and accepted (and audited) only on the trusted UI channel with the UI secret;
- units are cleaned up afterwards.

The approval-broker units are default-off; the script stages them by hand for
the test and removes them at the end. It refuses to run as root and requires an
installed Celina venv.

## Reproduction

```bash
wsl --install -d Ubuntu-26.04 --no-launch
wsl -d Ubuntu-26.04 -u root -- bash -c 'apt-get update && apt-get install -y git python3 sudo; useradd -m -s /bin/bash owner; echo "owner ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/owner'
wsl -d Ubuntu-26.04 -u root -- bash -c 'su - owner -c "git clone https://github.com/rajendrakarukola17-cpu/rayanos-phase1.git rayanos"'
wsl -d Ubuntu-26.04 -u root -- bash -c 'mkdir -p /run/user/1000 && chown owner:owner /run/user/1000 && chmod 700 /run/user/1000; cd /home/owner/rayanos/macubuntu && runuser -u owner -- env HOME=/home/owner XDG_RUNTIME_DIR=/run/user/1000 ./install.sh --fail-fast --profile default-8gb'
```
