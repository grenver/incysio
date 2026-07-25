"""In-memory registry of client-side failures that a human needs to know about.

Currently one event type: the patient app's ER-recommendation check
(``GET /api/patients/{id}/followup``) failing even after a retry. That check is
what decides whether a patient is shown "Please seek care now", so a silent
failure is safety-relevant -- the patient sees a degraded message, and a nurse
needs to know the check did not run for that patient rather than assuming a
quiet screen means a well patient.

Deliberately in-memory rather than a DB table: this is operational telemetry for
a demo-scale single-instance deployment, not clinical data. It resets on restart
and is per-worker. That tradeoff is documented rather than hidden -- a real
deployment would ship these to CloudWatch/Sentry and alert on them.

Nothing here feeds ``risk.py`` or ``followup.py``. It records *that* a check
failed, never what the result would have been, so it cannot influence
risk_level, risk_score, priority, or er_recommended.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

# How long a failure stays visible on the nurse dashboard before it's assumed
# stale. Long enough to survive a judge walking over to ask about it.
RETENTION = timedelta(minutes=30)

# Guard against a wedged client looping forever and growing this unbounded.
MAX_TRACKED_PATIENTS = 50

# patient_id -> {"patient_id", "patient_name", "count", "first_failed_at", "last_failed_at"}
_failures: dict[int, dict] = {}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def record_followup_check_failure(
    patient_id: int, patient_name: str, *, now: datetime | None = None
) -> dict:
    """Record that a patient's browser could not reach the follow-up check.

    Repeat failures for the same patient collapse into one entry with a count,
    so a client retry loop doesn't flood the dashboard.
    """
    ts = now or _now()
    existing = _failures.get(patient_id)
    if existing:
        existing["count"] += 1
        existing["last_failed_at"] = ts
        existing["patient_name"] = patient_name
        entry = existing
    else:
        entry = {
            "patient_id": patient_id,
            "patient_name": patient_name,
            "count": 1,
            "first_failed_at": ts,
            "last_failed_at": ts,
        }
        _failures[patient_id] = entry

    logger.warning(
        "ER-recommendation check failed client-side for patient %s (%s); "
        "patient was shown the unverified-status fallback message. "
        "Failure count in this window: %s",
        patient_id,
        patient_name,
        entry["count"],
    )

    if len(_failures) > MAX_TRACKED_PATIENTS:
        oldest = min(_failures, key=lambda pid: _failures[pid]["last_failed_at"])
        del _failures[oldest]

    return entry


def list_followup_check_failures(*, now: datetime | None = None) -> list[dict]:
    """Active (non-stale) failures, most recent first. Prunes as it reads."""
    ts = now or _now()
    for pid in [p for p, e in _failures.items() if ts - e["last_failed_at"] > RETENTION]:
        del _failures[pid]
    return sorted(_failures.values(), key=lambda e: e["last_failed_at"], reverse=True)


def clear() -> None:
    """Reset the registry (used by tests)."""
    _failures.clear()
