"""Unit tests for the client-side failure registry (app/client_events.py).

This registry exists so a nurse learns that a patient's ER-recommendation check
never ran. The safety-relevant properties are that a failure is recorded, that
repeat failures don't flood the dashboard, and that stale entries age out.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app import client_events


@pytest.fixture(autouse=True)
def _clean_registry():
    client_events.clear()
    yield
    client_events.clear()


def _t(minutes: int = 0) -> datetime:
    return datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc) + timedelta(minutes=minutes)


def test_records_a_failure():
    client_events.record_followup_check_failure(3, "Priya Patel", now=_t())
    active = client_events.list_followup_check_failures(now=_t())
    assert len(active) == 1
    assert active[0]["patient_id"] == 3
    assert active[0]["patient_name"] == "Priya Patel"
    assert active[0]["count"] == 1


def test_repeat_failures_collapse_into_one_entry_with_a_count():
    for i in range(5):
        client_events.record_followup_check_failure(3, "Priya Patel", now=_t(i))
    active = client_events.list_followup_check_failures(now=_t(5))
    assert len(active) == 1, "a retry loop must not flood the dashboard"
    assert active[0]["count"] == 5
    assert active[0]["first_failed_at"] == _t(0)
    assert active[0]["last_failed_at"] == _t(4)


def test_separate_patients_are_tracked_separately():
    client_events.record_followup_check_failure(3, "Priya Patel", now=_t())
    client_events.record_followup_check_failure(5, "Aisha Khan", now=_t(1))
    active = client_events.list_followup_check_failures(now=_t(2))
    assert {e["patient_id"] for e in active} == {3, 5}


def test_most_recent_failure_is_listed_first():
    client_events.record_followup_check_failure(3, "Priya Patel", now=_t())
    client_events.record_followup_check_failure(5, "Aisha Khan", now=_t(1))
    active = client_events.list_followup_check_failures(now=_t(2))
    assert [e["patient_id"] for e in active] == [5, 3]


def test_entry_still_active_just_inside_the_retention_window():
    client_events.record_followup_check_failure(3, "Priya Patel", now=_t())
    just_inside = _t() + client_events.RETENTION - timedelta(seconds=1)
    assert len(client_events.list_followup_check_failures(now=just_inside)) == 1


def test_entry_ages_out_past_the_retention_window():
    client_events.record_followup_check_failure(3, "Priya Patel", now=_t())
    past = _t() + client_events.RETENTION + timedelta(seconds=1)
    assert client_events.list_followup_check_failures(now=past) == []


def test_registry_is_bounded():
    for pid in range(client_events.MAX_TRACKED_PATIENTS + 10):
        client_events.record_followup_check_failure(pid, f"patient {pid}", now=_t(pid))
    active = client_events.list_followup_check_failures(now=_t(0))
    assert len(active) <= client_events.MAX_TRACKED_PATIENTS


def test_clear_empties_the_registry():
    client_events.record_followup_check_failure(3, "Priya Patel", now=_t())
    client_events.clear()
    assert client_events.list_followup_check_failures(now=_t()) == []
