# Release Gate Ledger

**Release SHA:** `13d52117677fe367b1e98c038ef7ad73bd6176e9` (`13d5211`)
**Frozen candidate:** tag `rc-candidate-13d5211`
**Verdict:** `NOT RELEASE-VERIFIED` / `NO-GO`
**Last updated:** 2026-12-19

The verdict flips only when every release gate below is `PASS` with linked
evidence that references the release SHA (or the candidate tag pointing at it).
A later push to `main` does not move this candidate: the tag is the release
identity, and sign-offs against a different SHA are void.

## Software gates (CI) - PASS

On `13d5211`, every required check is green:

- `lint`, `test`, `security` (Celina CI)
- `macubuntu test suite`, `lint-and-security-tests`
- `install / rollback / health layer` (ops layer)
- CodeQL x5 (`python`, `c-cpp`, `rust`, `javascript-typescript`, `actions`)
- `Codacy Security Scan`
- `release`: **skipped by design** - `.github/workflows/release.yml:3-9`
  declares `on: workflow_dispatch` only (a manual RC build with `contents: read`
  and artifact upload, not a publisher). It is not a broken trigger.

Code scanning: **0 open alerts** (2f13320 / triage recorded in
`docs/PENDING_WORK.md` PW-011).

## Release gates - BLOCKED

| Gate | Status | Blocker | Owner | Evidence needed | Evidence file |
| --- | --- | --- | --- | --- | --- |
| Hardware smoke | BLOCKED | No target hardware in this VM; G4-1..G4-8 are incomplete | UNASSIGNED (hardware lab / release owner) | Install -> run -> health -> rollback on real 8/16/32 GB Ubuntu 26.04 hardware, with device model, OS build and layer version; full G4 checklist in `docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md` (G4-1 clean install, G4-2 reboot persistence, G4-3 llama lifecycle, G4-4 8 GB memory pressure, G4-5 voice E2E, G4-6 cross-UID, G4-7 rollback, G4-8 uninstall). G4-6 is only PARTIAL: same-UID JSON ok, foreign UID `EACCES`, service-level UID check and D-04 island live run still missing. | `docs/release/HARDWARE_SMOKE.md` |
| Owner sign-off | BLOCKED | Pending repo/project owner review | UNASSIGNED (repo owner) | Explicit written sign-off naming this exact SHA (or tag) and the artifact digests - not a generic "LGTM". | `docs/release/OWNER_SIGNOFF.md` |
| Artifact signing | BLOCKED | No release signing key is provisioned in this VM | UNASSIGNED (release key holder) | Signed artifacts + published checksums + verification command output proving the signature validates against the release identity. | `docs/release/SIGNING_VERIFICATION.md` |
| UAT | BLOCKED | No UAT participants in this VM | UNASSIGNED (UAT coordinator) | Test script executed, per-scenario results pass/fail, tester identity and date. | `docs/release/UAT_RESULTS.md` |

Owner names are deliberately `UNASSIGNED`: `PRODUCTION_READINESS.md` records
that no accountable owner has been assigned to any gate, and inventing one here
would be false.

## Evidence file contract

Each of the four files is written by a human who actually has the evidence. It
must contain at least:

```text
Gate: <Hardware smoke | Owner sign-off | Artifact signing | UAT>
Status: PASS
Release SHA: 13d52117677fe367b1e98c038ef7ad73bd6176e9
Evidence: <log path, artifact URL, signature command output, or signed document>
```

`Status` must be exactly `PASS`; `BLOCKED`, `NOT VERIFIED`, `TBD` or a missing
Status line is refused. Placeholder text (`<...>`, `TODO`, `TBD`) is refused.
The release SHA must appear verbatim.

## Enforcement

`macubuntu/tools/check_release_gates.py` validates all four files against the
release SHA and exits non-zero unless every gate is `PASS`:

```bash
python3 macubuntu/tools/check_release_gates.py --sha 13d52117677fe367b1e98c038ef7ad73bd6176e9
```

Run it before any publish step. It reads evidence; it never creates or
"simulates" it.

## What is already done

- Implementation and the full software path: complete and CI-verified on this
  SHA (`docs/IMPLEMENTATION_REPORT.md`).
- Feature defaults and experimental gates: `docs/EXPERIMENTAL.md`,
  `celina_pkg/feature_registry.py`.
- Honest resource observations: `docs/G08_RUNTIME_MEASUREMENTS.md`,
  `BENCH.md`.

## What is not done

The four gates above. They require physical hardware, the repository owner, a
signing key and human testers - none of which exists in this VM. They stay
`BLOCKED` until a human supplies real evidence.
