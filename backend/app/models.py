"""ORM models: patients, checkins, alerts.

A checkin stores the raw symptom form, the vision model's structured output
(JSON), and the reasoning layer's synthesized result (risk + messages).
An alert is created when a checkin is escalated (medium/high risk).
"""
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    procedure: Mapped[str] = mapped_column(String(200), nullable=False)
    surgery_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Pre-op-to-follow-up journey fields. discharge_instructions is the
    # doctor's plain-text post-op guidance, shown to the patient and used as
    # direct grounding context for ask_question() (see models_ai/*.py).
    discharge_instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_appointment: Mapped[date | None] = mapped_column(Date, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    checkins: Mapped[list["Checkin"]] = relationship(
        back_populates="patient", cascade="all, delete-orphan", order_by="Checkin.created_at"
    )


class Checkin(Base):
    __tablename__ = "checkins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)

    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Raw symptom form the patient submitted (pain_level, fever_c, discharge, etc.)
    symptoms: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # Structured output from the vision layer (analyze_wound_photo)
    vision_output: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # Synthesized by the reasoning layer (synthesize_risk)
    risk_level: Mapped[str] = mapped_column(String(10), nullable=False, default="low")  # low|medium|high
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 0-100
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    patient_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    nurse_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    patient: Mapped["Patient"] = relationship(back_populates="checkins")
    alert: Mapped["Alert | None"] = relationship(
        back_populates="checkin", cascade="all, delete-orphan", uselist=False
    )


class Note(Base):
    """A short note tied to a patient. Three kinds, distinguished by `source`:

    - "nurse" (default): a nurse-authored message TO the patient -- shown on
      the patient's check-in view as "a message from your care team".
    - "patient": a patient-authored message TO their care team, sent from the
      "message your care team" box on the check-in view. visible_to_patient
      is True (a patient sees their own sent messages in the same thread as
      the nurse's replies) but it's only ever created by the patient-facing
      endpoint, never editable by the nurse.
    - "ai_concern": deterministically created by the backend (never the LLM
      itself -- see services.py/main.py) when ask_question()'s concern_flag
      comes back true. Forwards the patient's question + the AI's stated
      concern_reason to the nurse. Never shown to the patient
      (visible_to_patient=False) -- it's a one-way patient-to-nurse signal.
    """

    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="nurse")  # nurse|patient|ai_concern
    visible_to_patient: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Medication(Base):
    """A prescribed medication + schedule for a patient's recovery, tracked
    separately from the daily symptom check-in -- adherence (did I take my
    meds) is a different concern from reporting (how am I feeling today)."""

    __tablename__ = "medications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    dosage: Mapped[str] = mapped_column(String(100), nullable=False)
    scheduled_time: Mapped[str] = mapped_column(String(20), nullable=False)  # e.g. "8:00 AM"
    taken: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class QaMessage(Base):
    """One exchange in the patient's free-text Q&A history (AskChatBox). A
    bounded window of the most recent rows is fed back into ask_question()
    as additional prompt context (see main.py's ask endpoint) so the
    assistant has continuity across a reload, without unbounded prompt
    growth -- the window is capped client-side (last ~5), not by storing
    less than the full history here."""

    __tablename__ = "qa_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    concern_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    checkin_id: Mapped[int] = mapped_column(ForeignKey("checkins.id"), nullable=False)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), nullable=False)

    risk_level: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")  # open|acknowledged
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    checkin: Mapped["Checkin"] = relationship(back_populates="alert")
