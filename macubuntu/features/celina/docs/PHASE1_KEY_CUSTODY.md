# Phase 1 — HMAC snapshot-key custody design (2026-12-09)

Status: **design + minimal guards implemented; key storage backend is an
operator decision, not wired to any production path.**
`backup_validation` signs snapshot manifests with a caller-held raw key
file. This document records the threat model, custody rules, rotation/
revocation/loss procedures, and the honest limits of symmetric HMAC
evidence. Guards: `test_phase1_key_custody.py`.

## What the signature does and does not prove

- HMAC-SHA256 over the canonical manifest body with a secret key proves
  the manifest (store, snapshot hash, integrity result, probe rows) was
  produced by a holder of the key and not altered since — *against
  anyone without the key*.
- It is **symmetric**: whoever can verify can also forge. It is suitable
  for single-operator tamper-evidence and corruption detection. It is
  **not** third-party attestation or non-repudiation. Asymmetric signing
  (e.g. Ed25519 with a public verify key) is future work if independent
  verification by a party who must not be able to sign is ever required.
- A valid signature proves who signed, never that a snapshot is safe to
  restore (content validation is separate, and in-place restore remains
  disabled regardless).

## Key facts enforced today (code)

- Key file: 16–1024 raw bytes; symlinked/non-regular refused; on POSIX
  group/world-readable (`mode & 077 != 0`) refused. (Windows: the mode
  check is skipped — ACLs are not inspected; signing on Windows is
  therefore weaker custody. Prefer a POSIX host for key operations.)
- Manifests record `key_id` = first 16 hex chars of
  `SHA-256(key)` (`key_fingerprint`), in both single and set manifests.
  Adding the field is backward/forward compatible: verification strips
  only `signature`, so pre-`key_id` manifests still verify and new
  manifests verify under older code.
- `generate_key_file()` creates keys CSPRNG-random (`secrets`), size
  32 bytes by default (16 accepted for legacy), create-exclusive
  (never overwrites), 0600 on POSIX. Never generate keys with `echo`
  — a trailing newline silently becomes key material.

## Custody rules (operator obligations; not machine-enforced beyond the above)

1. **Separate locations:** the key file must never live in a snapshot,
   manifest, quarantine, or backup directory, nor in the repo. Anyone
   who can rewrite both snapshot and key can forge evidence perfectly;
   separation is what makes the signature mean anything. (No code check
   enforces distance between paths — the operator's layout is the control.)
2. **Back up the key itself, encrypted, offline:** key loss permanently
   breaks the signed-evidence chain (snapshots remain content-validatable
   via `validate_snapshot`, but tamper-evidence is gone — by design, no
   recovery exists). At least one backup copy should exist under a
   separate passphrase/encryption or offline medium, itself access-logged.
   Options when this is wired for real: OS Secret Service/keychain entry
   (preferred where available) or a passphrase-encrypted file via an
   established tool (`age`/`gpg`) — neither is implemented here; a raw
   0600 file is the current prototype form factor.
3. **No environment variables, no argv, no logs:** keys travel by file
   path only. Env vars leak via `/proc/<pid>/environ` to same-user
   processes; argv leaks via process listings; key bytes are never
   logged or included in manifests (only the fingerprint prefix).
4. **Least access:** 0600, owned by the signing user; signing happens
   only in an operator-invoked step, never automatically by a daemon
   with a long-lived key handle in memory (future wiring must not pool
   the key in a long-running process).

## Rotation (key_id makes this possible)

1. `generate_key_file(new_path)` — a *new* path, always (overwrite refused).
2. Re-sign live snapshot evidence under the new key (new manifests carry
   the new `key_id`); keep the old key (offline is fine) until every
   manifest bearing the old `key_id` has expired or been re-signed.
   Verification selects the key file matching the manifest's `key_id`;
   overlapping validity is an operator choice recorded by which key
   files are retained, not by code-enforced expiry.
3. Destroying the retired key is a deliberate, logged operator action
   after step 2 completes; until then it must receive the same custody
   as a live key (it can still forge old-`key_id` manifests).

## Revocation (suspected compromise)

1. Treat every manifest bearing the compromised `key_id` as **unsigned
   evidence**: content may still be validated (`validate_snapshot`),
   but its signature proves nothing from the moment of compromise.
2. Generate a new key; independently re-validate snapshot content
   (hash/integrity/probe — not signature) and re-sign under the new
   `key_id` only for snapshots the operator affirmatively trusts.
3. Record the revocation (key_id, date, reason) alongside the evidence;
   verifiers must refuse `key_id`s on the revoked list before checking
   signatures. (A machine-readable revocation list is future wiring;
   today this is operator procedure.)

## Loss

There is no recovery path and none should be invented silently: a lost
key means signed manifests under its `key_id` are unverifiable forever.
Prevention is rule 2 (encrypted offline backup). Post-loss handling
follows the revocation procedure minus compromise suspicion.

## NOT VERIFIED / future wiring

- OS keyring integration (Secret Service / macOS Keychain / Windows DPAPI)
  and passphrase-KDF key wrapping.
- Machine-checked co-location distance between key and evidence paths.
- Revocation-list enforcement in verify paths.
- Asymmetric signing for independent verification.
- Any daemon-side signing integration (today: operator-invoked only).
