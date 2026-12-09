"""Admission gate prototype: state-machine checks only, no production wiring.

The prototype (celina_pkg.admission_gate) is default-off and not imported by
any runtime path. These tests pin its state transitions and fail-closed
record handling; they prove nothing about cross-process atomicity, real
locks, or crash durability (see PHASE1_ADMISSION_PROTOCOL_DESIGN.md).
"""
import json
from pathlib import Path

import pytest

from celina_pkg import admission_gate as ag


def _controller(tmp_path, boot_id="boot-1", name="record.json"):
    return ag.AdmissionController(tmp_path / name, boot_id=boot_id)


def test_enroll_admit_done_happy_path(tmp_path):
    gate = _controller(tmp_path)
    gate.enroll("dbus_service")
    token = gate.admit("dbus_service")
    assert gate.active_count() == 1
    gate.done(token)
    assert gate.active_count() == 0
    with pytest.raises(ag.AdmissionError):
        gate.done(token)  # double release


def test_unenrolled_participant_cannot_admit(tmp_path):
    gate = _controller(tmp_path)
    with pytest.raises(ag.NotEnrolled):
        gate.admit("os_events")


def test_close_denies_new_admissions_and_requires_drain(tmp_path):
    gate = _controller(tmp_path)
    gate.claim_controller("maint-1")
    gate.enroll("dbus_service")
    token = gate.admit("dbus_service")
    gate.begin_close("maint-1")
    with pytest.raises(ag.AdmissionClosed):
        gate.admit("dbus_service")
    assert gate.acquire_exclusion("maint-1") is False  # still drained-pending
    gate.done(token)
    assert gate.acquire_exclusion("maint-1") is True
    assert gate.state == ag.EXCLUSION


def test_wrong_controller_is_refused(tmp_path):
    gate = _controller(tmp_path)
    gate.claim_controller("maint-1")
    gate.enroll("svc")
    for call in (
        lambda: gate.begin_close("maint-2"),
        lambda: gate.acquire_exclusion("maint-2"),
        lambda: gate.complete_maintenance("maint-2"),
        lambda: gate.verify_and_reopen("maint-2", verified=True),
    ):
        with pytest.raises(ag.WrongController):
            call()


def test_reopen_requires_maintenance_and_verification(tmp_path):
    gate = _controller(tmp_path)
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    with pytest.raises(ag.AdmissionError):
        gate.verify_and_reopen("maint-1", verified=True)  # maintenance not done
    gate.complete_maintenance("maint-1")
    with pytest.raises(ag.AdmissionError):
        gate.verify_and_reopen("maint-1", verified=False)  # oracle says no
    gate.verify_and_reopen("maint-1", verified=True)
    assert gate.state == ag.OPEN


def test_review_blocks_until_verified_reopen(tmp_path):
    gate = _controller(tmp_path)
    gate.claim_controller("maint-1")
    gate.enroll("svc")
    token = gate.admit("svc")
    gate.enter_review("maint-1", "simulated failure")
    assert gate.state == ag.REVIEW
    with pytest.raises(ag.AdmissionClosed):
        gate.admit("svc")
    with pytest.raises(ag.AdmissionError):
        gate.verify_and_reopen("maint-1", verified=True)  # participant still active
    gate.done(token)
    gate.verify_and_reopen("maint-1", verified=True)
    assert gate.state == ag.OPEN


def test_closed_record_recovers_as_review_not_open(tmp_path):
    record = tmp_path / "record.json"
    gate = ag.AdmissionController(record, boot_id="boot-1")
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    restarted = ag.AdmissionController(record, boot_id="boot-1")
    assert restarted.state == ag.REVIEW
    assert restarted.recovered_closed is True
    restarted.enroll("svc")
    with pytest.raises(ag.AdmissionClosed):
        restarted.admit("svc")


def test_open_record_same_boot_resumes_open(tmp_path):
    record = tmp_path / "record.json"
    gate = ag.AdmissionController(record, boot_id="boot-1")
    gate.claim_controller("maint-1")
    restarted = ag.AdmissionController(record, boot_id="boot-1")
    assert restarted.state == ag.OPEN
    restarted.enroll("svc")
    assert restarted.admit("svc")


def test_open_record_other_boot_is_refused(tmp_path):
    record = tmp_path / "record.json"
    ag.AdmissionController(record, boot_id="boot-1")
    with pytest.raises(ag.StaleOrCorruptRecord):
        ag.AdmissionController(record, boot_id="boot-2")


def test_tampered_record_is_refused(tmp_path):
    record = tmp_path / "record.json"
    ag.AdmissionController(record, boot_id="boot-1")
    payload = json.loads(record.read_text(encoding="utf-8"))
    payload["state"] = "OPEN"
    payload["generation"] = 999  # checksum no longer matches
    record.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ag.StaleOrCorruptRecord):
        ag.AdmissionController(record, boot_id="boot-1")
