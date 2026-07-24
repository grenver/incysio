"""Pydantic schemas for API request/response bodies."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class SymptomForm(BaseModel):
    pain_level: int = 0                       # 0-10
    fever_c: float | None = None              # measured temperature in Celsius
    discharge_reported: bool = False
    redness_spreading_reported: bool = False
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


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    checkin_id: int
    patient_id: int
    risk_level: str
    status: str
    created_at: datetime


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str
    concern_flag: bool
    concern_reason: str


class NoteIn(BaseModel):
    text: str


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    text: str
    source: str              # "nurse" | "ai_concern"
    visible_to_patient: bool
    created_at: datetime
