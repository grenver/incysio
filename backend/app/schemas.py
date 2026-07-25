"""Pydantic schemas for API request/response bodies."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class SymptomForm(BaseModel):
    pain_level: int = Field(0, ge=0, le=10)
    fever_c: float | None = Field(None, ge=25.0, le=45.0)  # measured temperature in Celsius
    discharge_reported: bool = False
    redness_spreading_reported: bool = False
    warmth_reported: bool = False
    foul_odor_reported: bool = False
    notes: str = ""


class CheckinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    photo_url: str | None
    symptoms: dict
    vision_output: dict
    risk_level: str
    risk_score: int
    rationale: str
    patient_message: str
    nurse_summary: str
    created_at: datetime


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    procedure: str
    surgery_date: datetime
    discharge_instructions: str
    next_appointment: date | None
    created_at: datetime


class PatientSummary(BaseModel):
    """Patient row for the nurse dashboard list, with latest-checkin risk."""

    id: int
    name: str
    procedure: str
    surgery_date: datetime
    next_appointment: date | None
    latest_risk_level: str | None
    latest_risk_score: int | None
    latest_checkin_at: datetime | None
    open_alerts: int
    followup_priority: str          # "normal" | "high"
    er_recommended: bool


class FollowupOut(BaseModel):
    """Computed (not stored) follow-up priority for one patient -- see
    app/followup.py for the deterministic rules behind this."""

    priority: str                   # "normal" | "high"
    er_recommended: bool
    reasons: list[str]


class FollowupCheckFailureOut(BaseModel):
    """A patient whose browser couldn't complete the ER-recommendation check.

    Operational telemetry surfaced on the nurse dashboard so a human knows the
    check didn't run -- see app/client_events.py. Not clinical data.
    """

    patient_id: int
    patient_name: str
    count: int
    first_failed_at: datetime
    last_failed_at: datetime


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    checkin_id: int
    patient_id: int
    risk_level: str
    status: str
    created_at: datetime
    acknowledged_at: datetime | None


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str
    concern_flag: bool
    concern_reason: str


class ClinicianNoteOut(BaseModel):
    note: str


class NoteIn(BaseModel):
    text: str


class MedicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    name: str
    dosage: str
    scheduled_time: str
    taken: bool
    created_at: datetime


class MedicationTakenIn(BaseModel):
    taken: bool


class QaMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    question: str
    answer: str
    concern_flag: bool
    created_at: datetime


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    text: str
    source: str              # "nurse" | "ai_concern"
    visible_to_patient: bool
    created_at: datetime
