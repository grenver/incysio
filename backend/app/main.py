"""FastAPI app: patient check-in + nurse dashboard API."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import client_events
from .config import settings
from .db import get_db, init_db
from .followup import FollowupPriority, compute_followup_priority
from .models import Alert, Checkin, Medication, Note, Patient, QaMessage
from .models_ai import ask_question, draft_clinician_note
from .schemas import (
    AlertOut,
    AskRequest,
    AskResponse,
    CheckinOut,
    ClinicianNoteOut,
    FollowupCheckFailureOut,
    FollowupOut,
    MedicationOut,
    MedicationTakenIn,
    NoteIn,
    NoteOut,
    PatientOut,
    PatientSummary,
    QaMessageOut,
)
from .services import process_checkin


def _checkin_to_dict(c: Checkin) -> dict:
    """Adapt an ORM Checkin row to the plain dict shape compute_followup_priority
    (and, by the same convention, score_risk) expect -- keeps followup.py
    testable with plain dicts, no SQLAlchemy coupling."""
    return {"risk_level": c.risk_level, "vision_output": c.vision_output, "symptoms": c.symptoms}


def _followup_for(db: Session, patient_id: int) -> FollowupPriority:
    recent = (
        db.query(Checkin)
        .filter(Checkin.patient_id == patient_id)
        .order_by(Checkin.created_at.asc())
        .all()
    )
    return compute_followup_priority([_checkin_to_dict(c) for c in recent])


app = FastAPI(title="Post-Op Recovery Assistant API", version="0.1.0")

# Dev CORS: React dev server (Vite) on 5173.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(settings.upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "model_provider": settings.model_provider}


# ------------------------------------------------------------------ patients
@app.get("/api/patients", response_model=list[PatientSummary])
def list_patients(db: Session = Depends(get_db)) -> list[PatientSummary]:
    """Nurse dashboard list: each patient with their latest-checkin risk,
    sorted highest-risk first."""
    patients = db.query(Patient).all()
    summaries: list[PatientSummary] = []
    for p in patients:
        latest = (
            db.query(Checkin)
            .filter(Checkin.patient_id == p.id)
            .order_by(Checkin.created_at.desc())
            .first()
        )
        open_alerts = (
            db.query(func.count(Alert.id))
            .filter(Alert.patient_id == p.id, Alert.status == "open")
            .scalar()
        )
        followup = _followup_for(db, p.id)
        summaries.append(
            PatientSummary(
                id=p.id,
                name=p.name,
                procedure=p.procedure,
                surgery_date=p.surgery_date,
                next_appointment=p.next_appointment,
                latest_risk_level=latest.risk_level if latest else None,
                latest_risk_score=latest.risk_score if latest else None,
                latest_checkin_at=latest.created_at if latest else None,
                open_alerts=open_alerts or 0,
                followup_priority=followup.priority,
                er_recommended=followup.er_recommended,
            )
        )

    rank = {"high": 3, "medium": 2, "low": 1, None: 0}
    summaries.sort(
        key=lambda s: (rank.get(s.latest_risk_level, 0), s.latest_risk_score or 0),
        reverse=True,
    )
    return summaries


@app.get("/api/patients/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: int, db: Session = Depends(get_db)) -> Patient:
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@app.get("/api/patients/{patient_id}/checkins", response_model=list[CheckinOut])
def patient_checkins(patient_id: int, db: Session = Depends(get_db)) -> list[Checkin]:
    """Full check-in timeline for a patient (oldest first -> shows the trend)."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    return (
        db.query(Checkin)
        .filter(Checkin.patient_id == patient_id)
        .order_by(Checkin.created_at.asc())
        .all()
    )


@app.get("/api/patients/{patient_id}/followup", response_model=FollowupOut)
def patient_followup(patient_id: int, db: Session = Depends(get_db)) -> FollowupOut:
    """Computed (not stored) follow-up priority -- see app/followup.py for
    the deterministic rules. Never influenced by ask_question()'s
    concern_flag; that only ever creates a nurse-visible note (see the ask
    endpoint below)."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    result = _followup_for(db, patient_id)
    return FollowupOut(priority=result.priority, er_recommended=result.er_recommended, reasons=result.reasons)


@app.post("/api/patients/{patient_id}/followup/report-check-failure", status_code=202)
def report_followup_check_failure(patient_id: int, db: Session = Depends(get_db)) -> dict:
    """The patient app calls this when it cannot complete the ER-recommendation
    check (after its own retry). Records + logs the failure so a nurse can see
    the check didn't run -- see app/client_events.py.

    Deliberately does NOT 404 on an unknown patient: a stale patient_id is one
    of the reasons the check fails in the first place, and losing the signal is
    worse than recording it against an unknown name. Purely observational --
    nothing here feeds followup.py or risk.py.
    """
    patient = db.get(Patient, patient_id)
    name = patient.name if patient else f"unknown patient #{patient_id}"
    entry = client_events.record_followup_check_failure(patient_id, name)
    return {"recorded": True, "count": entry["count"]}


@app.get("/api/followup/check-failures", response_model=list[FollowupCheckFailureOut])
def list_followup_check_failures() -> list[FollowupCheckFailureOut]:
    """Recent client-side ER-check failures, for the nurse dashboard indicator."""
    return [FollowupCheckFailureOut(**e) for e in client_events.list_followup_check_failures()]


# ------------------------------------------------------------------ check-in
@app.post("/api/patients/{patient_id}/checkins", response_model=CheckinOut)
async def create_checkin(
    patient_id: int,
    symptoms: str = Form(...),  # JSON string of SymptomForm
    photo: UploadFile | None = File(None),
    db: Session = Depends(get_db),
) -> Checkin:
    """Patient daily check-in: photo + symptom form -> risk assessment."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")

    try:
        symptom_data = json.loads(symptoms)
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="symptoms must be valid JSON")

    image_bytes: bytes | None = None
    photo_url: str | None = None
    if photo is not None:
        image_bytes = await photo.read()
        ext = os.path.splitext(photo.filename or "")[1].lower() or ".jpg"
        fname = f"{uuid.uuid4().hex}{ext}"
        with open(os.path.join(settings.upload_dir, fname), "wb") as f:
            f.write(image_bytes)
        photo_url = f"/uploads/{fname}"

    return process_checkin(
        db,
        patient_id=patient_id,
        symptoms=symptom_data,
        image_bytes=image_bytes,
        photo_url=photo_url,
    )


# ------------------------------------------------------------------ ask
_QA_HISTORY_WINDOW = 5  # bounded window fed back as prompt context, not full history


@app.get("/api/patients/{patient_id}/qa-history", response_model=list[QaMessageOut])
def qa_history(patient_id: int, db: Session = Depends(get_db)) -> list[QaMessage]:
    """Full Q&A history for a patient, oldest first -- lets AskChatBox load
    prior exchanges on mount instead of starting empty each reload."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    return (
        db.query(QaMessage)
        .filter(QaMessage.patient_id == patient_id)
        .order_by(QaMessage.created_at.asc())
        .all()
    )


@app.post("/api/patients/{patient_id}/ask", response_model=AskResponse)
def ask_patient_question(
    patient_id: int, body: AskRequest, db: Session = Depends(get_db)
) -> AskResponse:
    """Free-text Q&A about a patient's own recovery, grounded in their latest
    check-in, their discharge_instructions, and a bounded window of their own
    recent Q&A history (direct context injection, see models_ai/*.py) so the
    assistant has continuity across a reload without unbounded prompt growth.
    Each successful exchange is persisted to qa_messages afterward.

    If the model's concern_flag comes back true, this endpoint -- not the
    LLM -- deterministically forwards the question to the nurse as an
    ai_concern note. That "if flag true, always notify" rule is a fixed
    piece of code, exactly like risk.py's rules; the LLM only ever supplies
    the flag/reason, never acts on it."""
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    latest = (
        db.query(Checkin)
        .filter(Checkin.patient_id == patient_id)
        .order_by(Checkin.created_at.desc())
        .first()
    )
    recent_history = (
        db.query(QaMessage)
        .filter(QaMessage.patient_id == patient_id)
        .order_by(QaMessage.created_at.desc())
        .limit(_QA_HISTORY_WINDOW)
        .all()
    )
    patient_context = {
        "procedure": patient.procedure,
        "surgery_date": patient.surgery_date.isoformat(),
        "discharge_instructions": patient.discharge_instructions,
        "latest_risk_level": latest.risk_level if latest else None,
        "latest_symptoms": latest.symptoms if latest else None,
        "latest_vision_findings": latest.vision_output if latest else None,
        "recent_qa_history": [
            {"question": m.question, "answer": m.answer}
            for m in reversed(recent_history)
        ],
    }
    result = ask_question(patient_context, body.question)

    db.add(
        QaMessage(
            patient_id=patient_id,
            question=body.question,
            answer=result.answer,
            concern_flag=result.concern_flag,
        )
    )

    if result.concern_flag:
        db.add(
            Note(
                patient_id=patient_id,
                text=(
                    f'Patient asked: "{body.question}"\n'
                    f"AI-flagged concern: {result.concern_reason}"
                ),
                source="ai_concern",
                visible_to_patient=False,
            )
        )
    db.commit()

    return AskResponse(
        answer=result.answer,
        concern_flag=result.concern_flag,
        concern_reason=result.concern_reason,
    )


# ------------------------------------------------------------------ clinician note
@app.post("/api/patients/{patient_id}/clinician-note", response_model=ClinicianNoteOut)
def get_clinician_note(patient_id: int, db: Session = Depends(get_db)) -> ClinicianNoteOut:
    """AI-drafted SOAP-style note for the nurse to review before handing to
    the attending doctor -- reuses the patient's latest check-in data, no
    new AI subsystem. Nothing here is sent anywhere; it's drafted on demand
    and the nurse decides whether/how to use it."""
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    latest = (
        db.query(Checkin)
        .filter(Checkin.patient_id == patient_id)
        .order_by(Checkin.created_at.desc())
        .first()
    )
    if not latest:
        raise HTTPException(status_code=404, detail="Patient has no check-ins yet")

    patient_context = {
        "procedure": patient.procedure,
        "surgery_date": patient.surgery_date.isoformat(),
    }
    checkin_dict = {
        "vision_output": latest.vision_output,
        "symptoms": latest.symptoms,
        "risk_level": latest.risk_level,
        "risk_score": latest.risk_score,
        "rationale": latest.rationale,
    }
    result = draft_clinician_note(patient_context, checkin_dict)
    return ClinicianNoteOut(note=result.note)


# ------------------------------------------------------------------ notes
@app.get("/api/patients/{patient_id}/notes", response_model=list[NoteOut])
def list_notes(
    patient_id: int, visible_to_patient: bool | None = None, db: Session = Depends(get_db)
) -> list[Note]:
    """Notes for a patient, newest first. Two kinds live in the same table
    (see models.Note) -- pass ?visible_to_patient=true to get only the
    nurse-authored, patient-facing ones (what the patient view should use so
    it never surfaces an ai_concern note back to the patient it's about).
    The nurse view calls this with no filter to see both kinds."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    q = db.query(Note).filter(Note.patient_id == patient_id)
    if visible_to_patient is not None:
        q = q.filter(Note.visible_to_patient == visible_to_patient)
    return q.order_by(Note.created_at.desc()).all()


@app.post("/api/patients/{patient_id}/notes", response_model=NoteOut)
def create_note(patient_id: int, body: NoteIn, db: Session = Depends(get_db)) -> Note:
    """Nurse-authored note to the patient. source/visible_to_patient are not
    caller-supplied -- always "nurse"/True here; the only other way a Note
    gets created is the deterministic ai_concern path in the ask endpoint."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Note text cannot be empty")
    note = Note(
        patient_id=patient_id, text=body.text.strip(), source="nurse", visible_to_patient=True
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@app.post("/api/patients/{patient_id}/notes/patient-message", response_model=NoteOut)
def create_patient_message(patient_id: int, body: NoteIn, db: Session = Depends(get_db)) -> Note:
    """Patient-authored message to their care team, from the "message your
    care team" box on the check-in view. Separate endpoint from the
    nurse-facing create_note above so source/visible_to_patient can't be
    spoofed by either caller -- always "patient"/True here."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Note text cannot be empty")
    note = Note(
        patient_id=patient_id, text=body.text.strip(), source="patient", visible_to_patient=True
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


# ------------------------------------------------------------------ medications
@app.get("/api/patients/{patient_id}/medications", response_model=list[MedicationOut])
def list_medications(patient_id: int, db: Session = Depends(get_db)) -> list[Medication]:
    """Today's medication checklist for a patient -- separate from the daily
    symptom check-in (adherence vs. reporting, see models.Medication)."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    return (
        db.query(Medication)
        .filter(Medication.patient_id == patient_id)
        .order_by(Medication.scheduled_time.asc())
        .all()
    )


@app.patch("/api/patients/{patient_id}/medications/{medication_id}", response_model=MedicationOut)
def set_medication_taken(
    patient_id: int, medication_id: int, body: MedicationTakenIn, db: Session = Depends(get_db)
) -> Medication:
    medication = db.get(Medication, medication_id)
    if not medication or medication.patient_id != patient_id:
        raise HTTPException(status_code=404, detail="Medication not found")
    medication.taken = body.taken
    db.commit()
    db.refresh(medication)
    return medication


# ------------------------------------------------------------------ alerts
@app.get("/api/alerts", response_model=list[AlertOut])
def list_alerts(status: str | None = None, db: Session = Depends(get_db)) -> list[Alert]:
    q = db.query(Alert)
    if status:
        q = q.filter(Alert.status == status)
    return q.order_by(Alert.created_at.desc()).all()


@app.post("/api/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(alert_id: int, db: Session = Depends(get_db)) -> Alert:
    alert = db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.status = "acknowledged"
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert
