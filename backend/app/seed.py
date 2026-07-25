"""Seed the database with synthetic patients and check-in histories.

IMPORTANT: no real patient data or photos. Wound images are generated SVG
placeholders, clearly labelled "SYNTHETIC", tinted to match the vision
redness reading so the redness-trend demo visual works end to end.

Run:  python -m app.seed
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

from .config import settings
from .db import SessionLocal, init_db
from .models import Alert, Checkin, Medication, Note, Patient
from .models_ai import synthesize_risk
from .models_ai.schemas import VisionFindings

_REDNESS_COLOR = {
    "none": "#f6cbb6",
    "mild": "#f0a98c",
    "moderate": "#e07a5f",
    "severe": "#c1352a",
}


def _placeholder_svg(patient: str, day: int, vision: VisionFindings) -> str:
    """A clinical annotation diagram, not a photo-substitute: draws the
    incision, then overlays labeled callouts for whatever the vision model
    actually detected this check-in. This is deliberately NOT trying to look
    like a real photo (no rights/ethics issue, no real patient images) --
    it's a visualization of vision_output, which is itself evidence of the
    vision layer's structured output rather than a workaround for missing
    photos."""
    redness = vision.redness
    halo = _REDNESS_COLOR.get(redness, "#f6cbb6")
    halo_r = {"none": 60, "mild": 80, "moderate": 110, "severe": 140}.get(redness, 60)
    halo_rx = halo_r * (1.9 if vision.redness_spreading else 1.0)

    callouts: list[str] = []
    y = 235
    if redness != "none":
        spread = " (spreading)" if vision.redness_spreading else ""
        callouts.append((y, f"redness: {redness}{spread}", "#c1352a" if redness in ("moderate", "severe") else "#9a5a3a"))
        y += 16
    if vision.swelling != "none":
        callouts.append((y, f"swelling: {vision.swelling}", "#9a5a3a"))
        y += 16
    if vision.discharge != "none":
        callouts.append((y, f"discharge: {vision.discharge}", "#b7791f" if vision.discharge == "purulent" else "#9a5a3a"))
        y += 16
    if vision.wound_edge_separation:
        callouts.append((y, "wound edge separation (dehiscence)", "#c1352a"))
        y += 16

    callout_svg = "".join(
        f'<text x="20" y="{cy}" font-family="sans-serif" font-size="12" font-weight="700" fill="{color}">▸ {label}</text>'
        for cy, label, color in callouts
    )
    discharge_dot = (
        '<circle cx="200" cy="150" r="10" fill="#d9c86b" opacity="0.9" stroke="#7a4a3a" stroke-width="1"/>'
        if vision.discharge in ("serous", "purulent")
        else ""
    )
    dehiscence_marks = (
        '<g stroke="#c1352a" stroke-width="2" stroke-dasharray="3,3">'
        '<line x1="195" y1="142" x2="195" y2="158"/><line x1="205" y1="142" x2="205" y2="158"/></g>'
        if vision.wound_edge_separation
        else ""
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300" viewBox="0 0 400 300">
  <rect width="400" height="300" fill="#f3e3d8"/>
  <ellipse cx="200" cy="150" rx="{halo_rx:.0f}" ry="{halo_r*0.7:.0f}" fill="{halo}" opacity="0.5"/>
  <line x1="130" y1="150" x2="270" y2="150" stroke="#7a4a3a" stroke-width="4"/>
  <g stroke="#7a4a3a" stroke-width="2">
    <line x1="145" y1="140" x2="145" y2="160"/><line x1="170" y1="140" x2="170" y2="160"/>
    <line x1="200" y1="140" x2="200" y2="160"/><line x1="230" y1="140" x2="230" y2="160"/>
    <line x1="255" y1="140" x2="255" y2="160"/>
  </g>
  {dehiscence_marks}
  {discharge_dot}
  <text x="200" y="24" font-family="sans-serif" font-size="14" fill="#5a5a5a" text-anchor="middle">SYNTHETIC — vision-model annotation diagram (no real photo)</text>
  {f'<rect x="10" y="221" width="230" height="{len(callouts) * 16 + 10}" fill="#fff" opacity="0.75" rx="4"/>' if callouts else ""}
  {callout_svg}
  <text x="200" y="285" font-family="sans-serif" font-size="12" fill="#5a5a5a" text-anchor="middle">{patient} — day {day} · confidence {vision.confidence:.2f}</text>
</svg>"""


def _save_placeholder(patient: str, day: int, vision: VisionFindings) -> str:
    os.makedirs(settings.upload_dir, exist_ok=True)
    slug = patient.lower().replace(" ", "_")
    fname = f"seed_{slug}_day{day}.svg"
    with open(os.path.join(settings.upload_dir, fname), "w", encoding="utf-8") as f:
        f.write(_placeholder_svg(patient, day, vision))
    return f"/uploads/{fname}"


# (VisionFindings, symptoms) per day, oldest first. Each row = one daily check-in.
_SCENARIOS: list[dict] = [
    {
        "name": "Maria Chen",
        "procedure": "Total knee replacement",
        "days_ago": 6,
        "discharge_instructions": (
            "Keep your knee elevated above heart level when resting. Use crutches or "
            "a walker for the first 2 weeks -- do not put full weight on the leg until "
            "your surgeon clears you. Ice 20 minutes at a time, several times a day, "
            "to control swelling. Do your physical therapy exercises daily. Take "
            "blood thinners exactly as prescribed to prevent clots -- watch for calf "
            "pain or swelling and call immediately if it occurs."
        ),
        "next_appointment_days": 14,
        "medications": [
            ("Enoxaparin (Lovenox)", "40 mg subcutaneous injection", "8:00 AM"),
            ("Acetaminophen", "650 mg", "8:00 AM"),
            ("Acetaminophen", "650 mg", "8:00 PM"),
        ],
        "timeline": [  # healing well throughout
            (VisionFindings(redness="mild", swelling="mild", confidence=0.9,
                            observations="Clean incision, mild expected redness."),
             {"pain_level": 4, "fever_c": 36.9}),
            (VisionFindings(redness="mild", swelling="none", confidence=0.91,
                            observations="Redness settling, edges well approximated."),
             {"pain_level": 3, "fever_c": 36.8}),
            (VisionFindings(redness="none", swelling="none", confidence=0.93,
                            observations="Incision healing well, no concerns."),
             {"pain_level": 2, "fever_c": 36.7}),
        ],
    },
    {
        "name": "James Okoro",
        "procedure": "Laparoscopic appendectomy",
        "days_ago": 5,
        "discharge_instructions": (
            "You may shower 24 hours after surgery, but avoid baths or swimming for "
            "2 weeks. Gradually increase activity as tolerated; avoid heavy lifting "
            "(more than 10 lbs) for 2 weeks. A small amount of clear drainage from "
            "the incision sites is normal in the first day or two. Resume your "
            "regular diet as tolerated. Follow up if you develop fever, spreading "
            "redness, or worsening abdominal pain."
        ),
        "next_appointment_days": 10,
        "medications": [
            ("Cephalexin", "500 mg", "8:00 AM"),
            ("Cephalexin", "500 mg", "2:00 PM"),
            ("Cephalexin", "500 mg", "8:00 PM"),
            ("Ibuprofen", "400 mg as needed", "8:00 AM"),
        ],
        "timeline": [
            (VisionFindings(redness="mild", swelling="mild", discharge="serous", confidence=0.84,
                            observations="Small serous drainage, mild redness."),
             {"pain_level": 5, "fever_c": 37.4, "discharge_reported": True}),
            (VisionFindings(redness="mild", swelling="mild", confidence=0.86,
                            observations="Drainage resolved, healing on track."),
             {"pain_level": 3, "fever_c": 37.0}),
        ],
    },
    {
        "name": "Priya Patel",
        "procedure": "Cesarean section",
        "days_ago": 4,
        "discharge_instructions": (
            "Keep the incision clean and dry; pat dry after showering, do not scrub. "
            "No heavy lifting (nothing heavier than your baby) or driving for 2 "
            "weeks. Wear loose, breathable clothing over the incision. Some cramping "
            "and light bleeding is normal, but call your care team right away for "
            "heavy bleeding (soaking a pad in under an hour), fever, or "
            "foul-smelling discharge."
        ),
        "next_appointment_days": 7,
        "medications": [
            ("Amoxicillin-clavulanate", "875 mg", "8:00 AM"),
            ("Amoxicillin-clavulanate", "875 mg", "8:00 PM"),
            ("Ibuprofen", "600 mg", "8:00 AM"),
            ("Docusate sodium (stool softener)", "100 mg", "8:00 PM"),
        ],
        # Clear deterioration then recovery -- the headline demo case, and
        # the one scenario that shows the loop actually closing on screen:
        # photo -> AI flags it -> nurse notified -> nurse contacts patient
        # (interstitial_notes below) -> patient improves -> next check-in
        # confirms it (day 4).
        "timeline": [
            (VisionFindings(redness="mild", swelling="mild", confidence=0.88,
                            observations="Incision clean, mild redness at edges."),
             {"pain_level": 4, "fever_c": 37.1}),
            (VisionFindings(redness="moderate", redness_spreading=True, swelling="moderate",
                            discharge="serous", confidence=0.83,
                            observations="Redness spreading past margin, thin drainage."),
             {"pain_level": 6, "fever_c": 37.9, "redness_spreading_reported": True,
              "discharge_reported": True}),
            (VisionFindings(redness="severe", redness_spreading=True, swelling="moderate",
                            discharge="purulent", confidence=0.87,
                            observations="Marked erythema with purulent drainage; concerning for SSI."),
             {"pain_level": 8, "fever_c": 38.6, "redness_spreading_reported": True,
              "discharge_reported": True, "notes": "Feels hot and unwell."}),
            (VisionFindings(redness="mild", swelling="mild", discharge="serous", confidence=0.85,
                            observations="Erythema and drainage improving after treatment; healing direction reversed."),
             {"pain_level": 4, "fever_c": 37.2, "discharge_reported": True,
              "notes": "Feeling much better since the antibiotics started."}),
        ],
        "interstitial_notes": [
            (3, "Called patient following yesterday's high-risk alert -- reviewed signs of "
                "infection, started on oral antibiotics per attending, and asked her to "
                "check in again tomorrow so we can confirm things are turning around."),
        ],
    },
    {
        "name": "Robert Feld",
        "procedure": "Inguinal hernia repair",
        "days_ago": 3,
        "discharge_instructions": (
            "Avoid heavy lifting, straining, or strenuous activity for 4-6 weeks to "
            "let the repair heal. Support the incision with a hand or small pillow "
            "when coughing or sneezing. Mild groin discomfort and bruising is "
            "normal. Call your care team right away if the wound edges appear to "
            "open up, if you develop a fever, or if pain suddenly worsens."
        ),
        "next_appointment_days": 21,
        "medications": [
            ("Acetaminophen", "1000 mg", "8:00 AM"),
            ("Acetaminophen", "1000 mg", "8:00 PM"),
            ("Docusate sodium (stool softener)", "100 mg", "8:00 AM"),
        ],
        "timeline": [  # sudden spike: dehiscence + fever
            (VisionFindings(redness="mild", swelling="mild", confidence=0.9,
                            observations="Healing normally, mild redness."),
             {"pain_level": 3, "fever_c": 36.9}),
            (VisionFindings(redness="moderate", swelling="moderate", wound_edge_separation=True,
                            confidence=0.85,
                            observations="Wound edges have partially separated (dehiscence)."),
             {"pain_level": 7, "fever_c": 38.7, "notes": "Sharp pain, edge looks open."}),
        ],
    },
    {
        "name": "Aisha Khan",
        "procedure": "Mastectomy",
        "days_ago": 2,
        "discharge_instructions": (
            "If you have a surgical drain, empty and record output twice daily; "
            "your care team will tell you when it can be removed. Avoid raising "
            "your arm above shoulder height on the surgical side until cleared. "
            "Wear your compression garment as directed. Watch for fluid buildup "
            "(seroma), increasing redness, or fever, and report any of these "
            "promptly."
        ),
        "next_appointment_days": 12,
        "medications": [
            ("Cephalexin", "500 mg", "8:00 AM"),
            ("Cephalexin", "500 mg", "8:00 PM"),
            ("Oxycodone", "5 mg as needed", "8:00 AM"),
        ],
        "timeline": [  # low-confidence guard demonstrator
            (VisionFindings(redness="mild", swelling="none", confidence=0.38,
                            observations="Image blurry / poorly lit; low-confidence read."),
             {"pain_level": 3, "fever_c": 37.0}),
        ],
    },
    {
        "name": "David Nakamura",
        "procedure": "Open reduction internal fixation (ankle fracture)",
        "days_ago": 5,
        "discharge_instructions": (
            "Keep your leg elevated above heart level as much as possible for the "
            "first week to control swelling. Non-weight-bearing on the surgical "
            "leg -- use crutches at all times until cleared. Keep the splint/cast "
            "dry. Some swelling and bruising of the toes is normal; call if toes "
            "become cold, numb, or turn blue/dusky."
        ),
        "next_appointment_days": 14,
        "medications": [
            ("Enoxaparin (Lovenox)", "40 mg subcutaneous injection", "8:00 AM"),
            ("Oxycodone", "5 mg as needed", "8:00 AM"),
            ("Docusate sodium (stool softener)", "100 mg", "8:00 PM"),
        ],
        # Severe swelling only, everything else clean -- isolated-finding
        # variety for the annotation diagram (swelling-dominant case).
        "timeline": [
            (VisionFindings(redness="none", swelling="severe", confidence=0.89,
                            observations="Marked swelling around fixation site, no redness or drainage."),
             {"pain_level": 6, "fever_c": 37.0}),
            (VisionFindings(redness="mild", swelling="moderate", confidence=0.9,
                            observations="Swelling improving, mild expected redness at pin sites."),
             {"pain_level": 4, "fever_c": 36.9}),
        ],
    },
    {
        "name": "Grace Adeyemi",
        "procedure": "Gallbladder removal (laparoscopic cholecystectomy)",
        "days_ago": 3,
        "discharge_instructions": (
            "You may shower 24 hours after surgery. Avoid heavy lifting (more than "
            "10 lbs) for 1 week. A low-fat diet for the first few days can help "
            "with digestion. Mild shoulder pain from the surgical gas is normal "
            "and improves with walking. Call if you develop yellowing of the skin "
            "or eyes, persistent nausea/vomiting, or fever."
        ),
        "next_appointment_days": 10,
        "medications": [
            ("Acetaminophen", "650 mg", "8:00 AM"),
            ("Acetaminophen", "650 mg", "8:00 PM"),
            ("Ondansetron", "4 mg as needed for nausea", "12:00 PM"),
        ],
        # Redness spreading + swelling but discharge stays "none" -- exercises
        # the force_medium redness_spreading path without any discharge
        # finding at all, another combination not covered by existing patients.
        "timeline": [
            (VisionFindings(redness="mild", swelling="mild", confidence=0.87,
                            observations="Four small laparoscopic port-site incisions, healing normally."),
             {"pain_level": 3, "fever_c": 37.0}),
            (VisionFindings(redness="moderate", redness_spreading=True, swelling="mild", confidence=0.82,
                            observations="Redness extending beyond one port site, no drainage."),
             {"pain_level": 5, "fever_c": 37.3, "redness_spreading_reported": True}),
        ],
    },
]


def seed() -> None:
    init_db()
    db = SessionLocal()
    try:
        # Idempotent-ish: clear existing seed data first.
        db.query(Alert).delete()
        db.query(Note).delete()
        db.query(Medication).delete()
        db.query(Checkin).delete()
        db.query(Patient).delete()
        db.commit()

        now = datetime.now(timezone.utc)
        for sc in _SCENARIOS:
            surgery_date = now - timedelta(days=sc["days_ago"] + 1)
            patient = Patient(
                name=sc["name"],
                procedure=sc["procedure"],
                surgery_date=surgery_date,
                discharge_instructions=sc["discharge_instructions"],
                next_appointment=date.today() + timedelta(days=sc["next_appointment_days"]),
            )
            db.add(patient)
            db.flush()

            for med_name, dosage, scheduled_time in sc.get("medications", []):
                db.add(
                    Medication(
                        patient_id=patient.id,
                        name=med_name,
                        dosage=dosage,
                        scheduled_time=scheduled_time,
                        taken=False,
                    )
                )

            n = len(sc["timeline"])
            interstitial_notes = {day: text for day, text in sc.get("interstitial_notes", [])}
            for i, (vision, symptoms) in enumerate(sc["timeline"]):
                day = i + 1
                created = now - timedelta(days=(n - 1 - i))
                result = synthesize_risk(vision, symptoms)
                photo_url = _save_placeholder(sc["name"], day, vision)

                checkin = Checkin(
                    patient_id=patient.id,
                    photo_url=photo_url,
                    symptoms=symptoms,
                    vision_output=vision.to_dict(),
                    risk_level=result.risk_level,
                    risk_score=result.risk_score,
                    rationale=result.rationale,
                    patient_message=result.patient_message,
                    nurse_summary=result.nurse_summary,
                    created_at=created,
                )
                db.add(checkin)
                db.flush()

                if result.risk_level in ("medium", "high"):
                    db.add(
                        Alert(
                            checkin_id=checkin.id,
                            patient_id=patient.id,
                            risk_level=result.risk_level,
                            status="open",
                            created_at=created,
                        )
                    )

                # Nurse-authored note showing the loop actually closing (AI
                # flags it -> nurse calls patient -> next check-in confirms
                # improvement), dated shortly after this check-in.
                if day in interstitial_notes:
                    db.add(
                        Note(
                            patient_id=patient.id,
                            text=interstitial_notes[day],
                            source="nurse",
                            visible_to_patient=True,
                            created_at=created + timedelta(hours=4),
                        )
                    )
            db.commit()

        print(f"Seeded {len(_SCENARIOS)} patients (provider={settings.model_provider}).")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
