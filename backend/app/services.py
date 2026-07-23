"""Application services: the check-in pipeline.

Ties the two model-layer calls to persistence and alert creation. Shared by
the API endpoint and the seed script so both exercise the same path.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import Alert, Checkin
from .models_ai import analyze_wound_photo, synthesize_risk
from .models_ai.schemas import VisionFindings


def process_checkin(
    db: Session,
    patient_id: int,
    symptoms: dict,
    image_bytes: bytes | None = None,
    photo_url: str | None = None,
    vision_override: VisionFindings | None = None,
) -> Checkin:
    """Run photo -> vision -> risk synthesis, persist, escalate if needed.

    `vision_override` lets the seeder inject controlled findings (to build a
    deliberate redness-trend demo) without needing a real image.
    """
    # 1. Vision layer
    if vision_override is not None:
        vision = vision_override
    else:
        vision = analyze_wound_photo(image_bytes or b"")

    # 2. Reasoning layer
    result = synthesize_risk(vision, symptoms)

    # 3. Persist
    checkin = Checkin(
        patient_id=patient_id,
        photo_url=photo_url,
        symptoms=symptoms,
        vision_output=vision.to_dict(),
        risk_level=result.risk_level,
        risk_score=result.risk_score,
        rationale=result.rationale,
        patient_message=result.patient_message,
        nurse_summary=result.nurse_summary,
    )
    db.add(checkin)
    db.flush()  # assign checkin.id

    # 4. Escalate medium/high to the nurse dashboard
    if result.risk_level in ("medium", "high"):
        db.add(
            Alert(
                checkin_id=checkin.id,
                patient_id=patient_id,
                risk_level=result.risk_level,
                status="open",
            )
        )

    db.commit()
    db.refresh(checkin)
    return checkin
