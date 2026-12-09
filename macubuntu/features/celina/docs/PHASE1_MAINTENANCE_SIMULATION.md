# Maintenance ordering simulation — not a coordinator

`celina_pkg.maintenance_simulator` is a **default-off, in-memory model** of a
possible maintenance sequence. It does not query or control services, timers,
sockets, jobs, processes or databases; acquire real locks; run maintenance; or
write a journal. There is no CLI, backend adapter, callback or production
integration. A `simulated-success` result is a fictional test outcome, **not
permission to perform an upgrade, migration or recovery**.

The caller supplies the entire hypothetical transcript, including future
observations and action outcomes. The model does not establish that this data is
complete, truthful, current, or even observable on a real system. In fact, a
fixture deliberately holds real disposable install/writer locks while the model
still reports simulated success: its lock events are labels, not actual flocks.
The model must never be used to decide whether a real host is quiescent.

## Fictional sequence being evaluated

1. Require a bounded list of distinct, syntactically valid trigger and service
   labels, at least one service, and a complete initial observation for those
   labels. Only `active` or `inactive` with no pending job are accepted; failed,
   unknown, transitional, missing and ambiguous observations refuse the model.
2. In the supplied order, simulate stopping initially active triggers, then
   initially active services. A missing, failed or unknown acknowledgement stops
   the scenario for manual review; it does not invent a restart or rollback.
3. Require a subsequent scripted observation of all listed units as inactive,
   with no pending jobs and a zero reported child count.
4. Simulate obtaining the install lock and then the writer lock, both
   nonblocking. Failed/unknown acquisition aborts; a fictional acquired install
   lock is released if the writer lock fails. Recheck the scripted stopped
   states and child count after both locks.
5. Record a fictional work event. A failed/uncertain scripted work outcome or
   changed post-work observation releases the fictional locks in reverse order
   and requires manual review. No real work or automatic rollback occurs.
6. After releasing both fictional locks, simulate restarting only services that
   were initially active, in reverse supplied order. Verify the scripted service
   states and that triggers are still inactive before restarting initially
   active triggers, again in reverse order. A failed/unknown acknowledgement or
   state mismatch requires manual review. Initially inactive units are not
   intentionally started.

The service list's ordering and the meaning of “child count” are supplied by the
fictional scenario. An empty trigger list is allowed, but does not prove that a
real host has no timers, socket activators, D-Bus triggers, or other launch
paths. The model cannot detect unlisted writers or activity between snapshots.
Its 128-label limit and limited state vocabulary are model restrictions, not a
systemd integration specification.

## Critical unresolved design questions

- Stopping services **before** the exclusive install lock can leave a restart or
  direct-launch window; a later observation cannot prove no work happened in
  between. Taking the exclusive lock first instead conflicts with participating
  services holding shared runtime leases. A real barrier and complete writer/
  trigger inventory must be designed and independently reviewed.
- Releasing locks **before** the simulated restart also creates a real-world
  race; holding them while launching the existing shared-lock bootstrap may
  deadlock or make launches fail. This model's ordering is a hypothesis, **not
  an approved operational protocol**. Refactor lock ownership/reentrancy and
  test a reviewed admission/restart strategy before integration.
- No service dependency graph, actual unit scope, process identity, in-flight
  work, inherited descriptor, nonparticipating writer, database/WAL state,
  timeout, trigger suppression or durable interruption state is verified. A
  systemd stop acknowledgement alone would not be sufficient.
- No backup, schema compatibility, migration, release publication, rollback,
  actual service recovery, crash/reboot or power-loss semantics exist here.
  Manual-review results are not a recovery tool, and the model cannot guarantee
  availability after a real failure.
- A real adapter and any executable maintenance capability require a separate
  design, a trustworthy deployment-specific inventory, coordination of all
  consumers, crash-recoverable records, disposable-VM/systemd tests and
  independent review. Until then do not wire this module into installers,
  launchers, release-switch APIs or user-facing upgrade commands.

See `PHASE1_WRITER_COORDINATION.md` for the existing partial gates and source
leads, and `PHASE1_RELEASE_PROTOTYPE.md` for the separate release prototypes.
