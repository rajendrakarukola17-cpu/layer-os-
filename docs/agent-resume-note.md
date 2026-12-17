# Agent resume note

Date: 2026-12-16. Candidate: `5e5dc807ab47dae6da703409dbcb6dce3ab18740` (main).

## State

- `.wslconfig` written at `C:\Users\USER\.wslconfig` with `memory=12GB`, `swap=6GB`,
  `autoMemoryReclaim=gradual`, `nestedVirtualization=true`. It takes effect only after
  a WSL restart.
- The owner must run, from a Windows terminal **outside** WSL:
  `wsl --shutdown`, then reopen the distro. This terminates every WSL process.

## First commands after restart

```bash
free -m                 # MemTotal must be >= 8192 MiB (expect ~11.7 GiB at 12GB)
ls -l /dev/kvm           # nested virtualization still exposed
wsl.exe --version       # record the WSL version
```

If Windows becomes unstable, fall back to `memory=10GB` in `.wslconfig`, restart again,
and record which value was used (an 8 GB guest still fits).

## Next work

1. Fresh disposable 8 GB guest overlay (preserve the existing guest), then T2:
   installer dry-run, uninterrupted live install, `--doctor`, `verify_layer.sh`,
   interruption/power-off matrix, uninstall drill, reboot checks.
2. T3 BD-1 admission matrix (default stays OFF until the owner's final yes).
3. T4 D-06 receipt-based uninstall implementation and guest drills.
4. T6 §F approval-group order with test clusters after each enablement.
5. T7 tracker reconciliation on one exact SHA.

Stop and report on any live-host action, token request, production pin change,
Windows instability, or any gate that would need a PASS without evidence.
