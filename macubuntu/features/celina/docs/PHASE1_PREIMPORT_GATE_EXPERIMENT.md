# Pre-import writer-lease experiment — not an admission barrier

**Test-only experiment; not a deployed bootstrap, coordinator or maintenance
procedure.** No installer, launcher, unit, writer-gate implementation, or
protected config code was changed for this experiment. Existing normal imports
still perform configuration setup before the D-Bus/event-loop writer lease.
The `DRY_RUN=1` config chmod fix is a separate narrow change; it does not fix
normal startup or stop direct writers.

`tests/test_phase1_preimport_gate_experiment.py` launches disposable Python
subprocesses with a test-created home and a test-created gate root. The test
script imports the existing `writer_gate` without importing `config`, acquires
its shared lease on an explicitly supplied fixture root, then imports `config`
while the same process holds that lease. This is a controlled ordering test,
**not** code installed into Celina. The test subprocess uses Python isolation
flags and an explicit source path; the production launcher has a different
startup path and environment.

## Observations from the tests

- With a fixture exclusive writer lease already held on the **same root**, the
  test script's pre-import shared lease is denied before it imports `config`;
  the fixture config file remains mode `0644` and its contents unchanged. This
  is narrower than a guarantee about all startup reads or all other imports.
- Without contention, the process imports `config` while holding the fixture
  shared lease, and a second process cannot acquire an exclusive fixture lease
  until the test process exits/releases it. Normal config import changes the
  fixture file's mode to `0600` as before.
- Acquiring a lease on one home/root is **not** enough if `TARGET_HOME` points
  config to a different home. A test holds the target root's exclusive lease;
  a script using the other root still imports config and changes the target
  fixture file. Resolving a mismatch only *after* config import is too late.
- The current writer gate requires an existing root. In a fresh-home fixture,
  it refuses before import and does not initialize that root. A first-run or
  recovery story must not silently create an unsafe alternate gate.
- The current gate descriptor is close-on-exec. A test acquires its shared
  lease and then executes a new interpreter; while that new process is alive,
  the fixture exclusive lease succeeds. Assuming the old lease survived `exec`
  is therefore wrong. In contrast, the install launcher explicitly marks its
  **install** lock descriptor inheritable; that does not enroll writers in the
  separate writer gate.
- Malformed fixture gate files (symlink, FIFO, directory, hard link or unsafe
  mode) are refused before config import in the tested cases. The existing
  gate's checks are not protection against all path/ancestor replacement races,
  untrusted same-user actors or incompatible filesystem semantics.

The existing `tests/test_phase1_admission_source_gaps.py` shows the opposite
ordering in normal mode: config import changes a fixture's mode before a later
writer lease is refused. Direct library/import paths, older code and other
nonparticipating processes can still bypass the gate entirely. Exclusive gate
ownership is not evidence that all SQLite connections, external users, child
processes or readers are stopped.

## Before even considering production integration

1. Choose a canonical, trusted installation identity shared by the launcher,
   config, installer and all data roots, including `TARGET_HOME`, `SUDO_USER`,
   `HOME`, XDG paths and explicit overrides. Specify behavior on mismatches,
   aliases, fresh homes, migration, permissions and multi-user installations.
2. Account for interpreter startup and imports *before* any gate code, along
   with all direct Python entry points, systemd units, older binaries, library
   APIs, workers, readers, triggers, child processes and external tools. It is
   not enough to put a single guard in the current bootstrap.
3. Design descriptor transfer or reacquisition across exec without an
   unprotected gap, and safe fork/child lifetime accounting. Reentrancy,
   leaked descriptors, foreground/daemon modes, crashes, lock ordering with
   `.install.lock`, and malicious descriptor or lockfile substitution need
   independent review. Holding a long-lived shared lease will change contention
   and can block an installer.
4. Design the distinct durable admission barrier and authenticated selective
   restart. A pre-import shared flock alone still admits new work after an
   exclusive lease is released, so it does not close the restart window. Its
   process-death semantics are not crash-recovery state and it cannot verify
   persistent data or health.
5. Validate complete implementation in a disposable supported VM with real
   service managers, interrupt/fork/exec races and recovery. These fixture
   experiments are not production validation and authorize no deployment.
