# Pending-document overclaim review (2026-12-10, read-only)

Method: keyword sweep (`every/all/always/never/prove/guarantee/…`)
over the 10 pending docs, followed by spot reads of the hits in
context. Limits: the sweep output was truncated at 40 hits/doc for
the longest files, and this is a wording/coverage review, not a
full semantic re-audit of every sentence. "Applied" below means
edited in this pass; "Proposed" means recorded here for owner
approval and **not** yet applied (except the two status records,
which carry a standing update-every-increment instruction).

## Findings

### 1. `docs/PHASE2_P2_05_TRUSTED_PATH_TRACE.md` — blanket claims REPLACED
Old wording ("fail-closed today by construction… no Tier-2 action
can currently succeed through the legacy path", "all funnel
through the denying gate", "every Tier-2 action denies… regardless
of entry point", "fail-closed denial everywhere") asserted
whole-tree coverage from a partial static trace. Replaced with:
per-path Inspected table (denial point + pre/post-denial effects),
an explicit UNKNOWN execution-site inventory (144 subprocess +
76 run_command sites, 70 files), sampled counter-surface (D-Bus
non-`ask_prompt` methods are UID-gated, not approval-bound;
`everyday_agents` lock exec is dead-by-dry-run-contract, not
approval-bound), and an Exists/Wired/Exercised separation for the
broker daemon. **Applied.**

### 2. `PHASE1_AGENT_HANDOFF.md` CURRENT STATUS — corrected
- P2-05 bullet repeated the blanket funnel claim → replaced with
  scoped wording + UNKNOWN inventory pointer. **Applied.**
- W2 bullet stated the OOBE/server-restart explanation as the
  operative cause ("queued commands may proceed if the OOBE
  clears") → replaced: cause UNKNOWN; not established whether W2
  started, queued, or exited; no completion notification received;
  nothing terminated, no duplicate started. **Applied.**
- Watch item (no change): line ~52 "TTS mock never played" is
  shorthand for the `_try_speak_svara` path traced in P2-01; keep
  that scope attached wherever repeated. Other sampled absolutes
  in the handoff body (e.g. `backend_status()["embed"]` always
  `"fallback"`, machine-checked "every DB opener named") are
  scoped to named modules/checks in context — acceptable as-is,
  worth keeping the scope words when quoting them.

### 3. `Work_Notes/PHASE_1_PROGRESS.md` — correction entry added
The P2-05 entry repeats the funnel/everywhere wording and the W2
entry leans on the OOBE explanation. History entries are
superseded by a new correction entry at the top of the file rather
than silently rewritten, except the W2 cause phrase, which was
amended in place to unknown-cause wording at owner direction.
**Applied (correction entry + W2 phrase).**

### 4. `PHASE1_COMPLETION_AUDIT.md` — mostly hedged; no blanket issue sampled
Sampled hits already carry scope ("fixture-verified only",
"not proof that all…", "proves dry-run/default-off *script
behavior>, not install effectiveness"). `_snapshot_prune` "defined
but never called" (line ~210) is a tree-scoped grep claim recorded
from earlier verification. No change proposed.

### 5. `PHASE1_UNINSTALL_OWNERSHIP_AUDIT.md` — hedged post-correction
Already rewritten per owner direction (cmp ≠ ownership, markers =
installer attestation, per-snapshot verification). Sampled
absolutes are definitions/normative statements in context
("Ownership = receipt + content match"). No change proposed.

### 6. `PHASE1_GEAR0_INVESTIGATION.md` — one minor overstatement
Line ~82: deliberate skips described as "bounded, never crash".
The committed A3 fix limits its no-crash claim to the malformed
cases actually tested. **Proposed (not applied):** qualify to
"bounded; no crash observed in the malformed cases tested".
Other sampled absolutes are either measured results with fixtures
named or explicitly hedged ("unmeasured", "not assessed here").

### 7. `PHASE1_PINNING_RESEARCH.md` — hedged; no issue sampled
HTTP 401s are recorded as unresolved access failures with cause
undistinguished (lines ~50-66); license applicability marked
unverified. Matches owner direction. No change proposed.

### 8. `docs/PHASE2_BASELINE.md` — scope words should travel with claims
"EVERY opener + `.db` literal named" (line ~97) is accurate only
with its scope: the machine-checked inventory over the
storage/export modules. **Proposed (not applied):** keep that
scope phrase attached wherever the claim is repeated. "Never
auto-migrate ✓" (line ~78) rests on fixture/default-off evidence;
acceptable in a baseline doc that also records enablement held.

### 9. `docs/PHASE2_P2_00_BASELINE_REVIEW.md` — one word
"mock-rejection proven" (line ~67) overstates reading+fixture
evidence slightly. **Proposed (not applied):** "mock-rejection
fixture-verified". The doc's main stance (gates are refusal
thresholds, profiles UNVERIFIED) already matches owner direction.

### 10. `docs/PHASE2_P2_01_VOICE_TRACE.md` — scoped as written
"never played" refers to the inspected `_try_speak_svara` path;
"selection necessarily falls back to mocks" / "cannot select a
real ASR/TTS backend" follow from the enumerated asset absence +
inspected selection code. Acceptable with those scopes intact; do
not quote the absolutes without them. No change proposed.

### 11. `docs/PHASE2_SUPPLEMENT.md` — excluded by design
Preserved historical Phase 2 proposal (verbatim). Its language is
plan/requirement text, not evidence claims from this project.
No edits proposed — preservation takes precedence.

## Net effect

One doc rewritten (P2-05), two living status records corrected
(handoff CURRENT STATUS, progress correction entry + W2 phrase),
three minor wording downgrades proposed for owner approval
(GEAR0_INVESTIGATION, PHASE2_BASELINE scope phrase,
P2_00 "proven"→"fixture-verified"), rest sampled-clean. Nothing
committed; all pending docs remain uncommitted pending owner
approval. W2 remains QUEUED/UNVERIFIED with cause unknown.
