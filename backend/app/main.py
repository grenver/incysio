"""FastAPI app: patient check-in + nurse dashboard API."""
from __future__ import annotations

import json
import os
import uuid

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db, init_db
from .models import Alert, Checkin, Note, Patient
from .models_ai import ask_question
from .schemas import (
    AlertOut,
    AskRequest,
    AskResponse,
    CheckinOut,
    NoteIn,
    NoteOut,
    PatientOut,
    PatientSummary,
)
from .services import process_checkin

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
        summaries.append(
            PatientSummary(
                id=p.id,
                name=p.name,
                procedure=p.procedure,
                surgery_date=p.surgery_date,
                latest_risk_level=latest.risk_level if latest else None,
                latest_risk_score=latest.risk_score if latest else None,
                latest_checkin_at=latest.created_at if latest else None,
                open_alerts=open_alerts or 0,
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
@app.post("/api/patients/{patient_id}/ask", response_model=AskResponse)
def ask_patient_question(
    patient_id: int, body: AskRequest, db: Session = Depends(get_db)
) -> AskResponse:
    """Free-text Q&A about a patient's own recovery. Stateless -- no message
    history persistence, grounded only in their latest check-in."""
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    latest = (
        db.query(Checkin)
        .filter(Checkin.patient_id == patient_id)
        .order_by(Checkin.created_at.desc())
        .first()
    )
    patient_context = {
        "procedure": patient.procedure,
        "surgery_date": patient.surgery_date.isoformat(),
        "latest_risk_level": latest.risk_level if latest else None,
        "latest_symptoms": latest.symptoms if latest else None,
        "latest_vision_findings": latest.vision_output if latest else None,
    }
    answer = ask_question(patient_context, body.question)
    return AskResponse(answer=answer)


# ------------------------------------------------------------------ notes
@app.get("/api/patients/{patient_id}/notes", response_model=list[NoteOut])
def list_notes(patient_id: int, db: Session = Depends(get_db)) -> list[Note]:
    """Nurse-to-patient notes, newest first -- so the patient view can just
    take the first one as "the latest message from your care team"."""
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    return (
        db.query(Note)
        .filter(Note.patient_id == patient_id)
        .order_by(Note.created_at.desc())
        .all()
    )


@app.post("/api/patients/{patient_id}/notes", response_model=NoteOut)
def create_note(patient_id: int, body: NoteIn, db: Session = Depends(get_db)) -> Note:
    if not db.get(Patient, patient_id):
        raise HTTPException(status_code=404, detail="Patient not found")
    if not body.text.strip():
        raise HTTPException(status_code=422, detail="Note text cannot be empty")
    note = Note(patient_id=patient_id, text=body.text.strip())
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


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
    db.commit()
    db.refresh(alert)
    return alert
