"""Abstract persistence thought experiment. No file, service, or gate I/O.

A successful sync is an ideal commit that cannot later roll back. Crash may
retain old/new/invalid/missing data for a pending write. These assumptions are
not guarantees about the existing installer or any supported filesystem.
"""
from collections import deque
from dataclasses import dataclass, replace


OPEN = "open@A"
CLOSED = "closed@A"
CORRUPT = "invalid"
MISSING = "missing"


@dataclass(frozen=True)
class RecordState:
    phase: str = "open"
    durable: str = OPEN
    pending: str | None = None
    safe: bool = True
    # Only a toy assertion that data are usable, not actual validation.
    work_started: bool = False


def step(s, event):
    """One ideal atomic event; None means refused, not a real gate decision."""
    if event == "begin-close" and s.phase == "open":
        return replace(s, phase="close-pending", pending=CLOSED)
    if event == "commit-close" and s.phase == "close-pending":
        return replace(s, phase="closed", durable=CLOSED, pending=None)
    if event == "mutate" and s.phase == "closed" and s.durable == CLOSED:
        return replace(s, phase="changed", safe=False, work_started=True)
    if event == "verify" and s.phase == "changed":
        return replace(s, phase="verified", safe=True)
    if event == "begin-open" and s.phase == "verified":
        return replace(s, phase="open-pending", pending=OPEN)
    if event == "commit-open" and s.phase == "open-pending":
        return replace(s, phase="done", durable=OPEN, pending=None)
    return None


EVENTS = ("begin-close", "commit-close", "mutate", "verify", "begin-open", "commit-open")


def reachable():
    paths = {RecordState(): ()}
    queue = deque(paths)
    while queue:
        s = queue.popleft()
        for event in EVENTS:
            after = step(s, event)
            if after is not None and after not in paths:
                paths[after] = paths[s] + (event,)
                queue.append(after)
    return paths


def crash_records(s):
    # Pending publication may be seen as old/new, or unusable; if no pending
    # publication, the last acknowledged value survives in this ideal model.
    possible = {s.durable, CORRUPT, MISSING}
    if s.pending is not None:
        possible.add(s.pending)
    return possible


def normal_admitted_after_crash(record, current_boot):
    # Merely a toy reader: valid same-boot OPEN admits, everything else refuses.
    # It cannot distinguish replay of an authentic old same-boot OPEN record.
    return record == f"open@{current_boot}"


def test_all_reachable_crash_points_refuse_unverified_changes():
    paths = reachable()
    assert {s.phase for s in paths} == {
        "open", "close-pending", "closed", "changed", "verified", "open-pending", "done"
    }
    for s, path in paths.items():
        for record in crash_records(s):
            admitted = normal_admitted_after_crash(record, "A")
            assert not admitted or s.safe, (path, record)
            # A new boot requires separately reviewed recovery, even from OPEN.
            assert not normal_admitted_after_crash(record, "B"), (path, record)
        if s.work_started and not s.safe:
            assert s.durable == CLOSED and s.pending is None
            assert step(s, "begin-open") is None


def test_mutation_must_wait_for_acknowledged_close():
    pending = step(RecordState(), "begin-close")
    assert pending.durable == OPEN
    assert step(pending, "mutate") is None
    committed = step(pending, "commit-close")
    changed = step(committed, "mutate")
    assert changed.durable == CLOSED and not changed.safe
    assert all(not normal_admitted_after_crash(r, "A") for r in crash_records(changed))


def test_reopen_failure_can_leave_either_closed_or_open_only_after_verification():
    s = RecordState()
    for event in ("begin-close", "commit-close", "mutate", "verify", "begin-open"):
        s = step(s, event)
    assert s.safe and s.pending == OPEN
    assert crash_records(s) == {OPEN, CLOSED, CORRUPT, MISSING}
    assert normal_admitted_after_crash(OPEN, "A")
    assert not any(normal_admitted_after_crash(r, "A") for r in (CLOSED, CORRUPT, MISSING))


def test_counterexample_if_work_starts_before_close_is_durable():
    pending = step(RecordState(), "begin-close")
    # Deliberately broken variant: mutate despite the uncommitted close.
    broken = replace(pending, safe=False, work_started=True)
    assert OPEN in crash_records(broken)
    assert normal_admitted_after_crash(OPEN, "A") and not broken.safe


def test_counterexample_if_durable_storage_rolls_back_to_old_open_record():
    s = RecordState()
    for event in ("begin-close", "commit-close", "mutate"):
        s = step(s, event)
    assert not s.safe and s.durable == CLOSED
    # This fault is deliberately OUTSIDE the ideal persistence model. A valid,
    # stale OPEN record cannot be distinguished by the toy same-boot reader.
    rolled_back_record = OPEN
    assert normal_admitted_after_crash(rolled_back_record, "A") and not s.safe
    assert not normal_admitted_after_crash(rolled_back_record, "B")


def test_unknown_missing_and_wrong_boot_records_fail_closed():
    for record in (CLOSED, CORRUPT, MISSING, "open@old", "", None):
        assert not normal_admitted_after_crash(record, "A")
