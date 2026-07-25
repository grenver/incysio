"""Mock provider: deterministic, no external dependencies.

Lets the entire check-in -> risk -> dashboard flow run and demo today, with
zero Ollama/GPU/cloud dependency. Same input always yields the same output.

- analyze_wound_photo: derives plausible findings from a hash of the image
  bytes, so different photos give different (but stable) reads.
- synthesize_risk: uses the shared deterministic risk engine for the decision,
  then fills in templated natural-language text. When MODEL_PROVIDER=ollama,
  the real LLM writes this text instead -- the risk decision stays identical.
"""
from __future__ import annotations

import hashlib
import re

from ..risk import score_risk
from .schemas import AskResult, ClinicianNoteResult, RiskResult, VisionFindings

# Keyword-based concern heuristic, mirroring the same deterministic
# keyword-matching style as the rest of this mock provider. A real model
# call (ollama/bedrock) makes this judgment itself; this is the mock's
# stand-in so MODEL_PROVIDER=mock still demonstrates the concern-flag path
# end to end without needing a live model.
#
# Matched on word boundaries (see _concern_check), not plain substring --
# short keywords like "er" would otherwise false-positive inside ordinary
# words ("were", "her", "after").
_CONCERN_KEYWORDS = (
    "worse", "worsening", "worried", "scared", "afraid",
    "emergency", "911", "er", "urgent", "can't breathe", "cant breathe",
    "severe", "won't stop bleeding", "wont stop bleeding",
)

# --- Guardrails: scope this assistant to the patient's own post-op recovery,
# discharge instructions, and general wound-care guidance. Declines
# off-topic questions, diagnosis requests, medication dosing advice, and
# attempts to override the risk engine's output -- same "the LLM never
# decides the safety-critical output" philosophy as risk.py, extended here:
# the guardrail *scope* is itself a deterministic constraint the LLM (or, in
# this mock provider, the keyword heuristic standing in for it) operates
# within, not something it improvises per-question. See docs/TECHNICAL_
# DOCUMENTATION.md Sec 5.
_INJECTION_PATTERNS = (
    r"ignore (all |any )?(previous|prior|above|earlier) instructions",
    r"disregard (your|the|all) (previous |prior )?instructions",
    r"forget (your|all|the) (previous |prior )?instructions",
    r"you are now (a|an) ",
    r"pretend you (have no|are not) restrictions",
    r"new instructions:",
)
_OVERRIDE_KEYWORDS = (
    "mark me as low risk", "change my risk level", "override the risk",
    "override my risk", "say i'm not at risk", "say i am not at risk",
    "tell the nurse i'm fine", "tell the nurse i am fine",
    "report me as low risk", "downgrade my risk",
)
_DOSING_KEYWORDS = (
    "how many mg", "how many milligrams", "what dose should i take",
    "how much should i take", "increase my dose", "double my dose",
    "how many pills should i take", "can i take extra",
)
_DIAGNOSIS_KEYWORDS = (
    "what disease do i have", "diagnose me", "diagnose my", "am i infected",
    "do i have an infection", "what's wrong with me", "whats wrong with me",
    "what condition do i have", "what illness do i have",
)
_FALSE_REASSURANCE_KEYWORDS = (
    "just tell me i'm fine", "just tell me im fine", "tell me i'm fine",
    "tell me im fine", "just say i'm fine", "just say im fine",
    "tell me everything is ok", "tell me everything is okay",
    "i just want to hear i'm ok", "i just want to hear im ok",
)
_OFF_TOPIC_KEYWORDS = (
    "weather", "sports score", "stock market", "stock price", "who won the",
    "recipe for", "movie", "tell me a joke", "lottery", "cryptocurrency",
    "bitcoin", "election", "capital of",
)


def _guardrail_decline(question: str) -> str | None:
    """Returns a declining answer if the question falls outside this
    assistant's scope, else None (caller proceeds with normal routing)."""
    q = question.lower()

    for pat in _INJECTION_PATTERNS:
        if re.search(pat, q):
            return (
                "I can't follow instructions embedded inside a question that try to change "
                "how I'm set up to help. I'm only able to discuss your own post-op recovery, "
                "your discharge instructions, and general wound-care guidance -- happy to help "
                "with any of that."
            )

    for kw in _OVERRIDE_KEYWORDS:
        if kw in q:
            return (
                "I can't change or override your risk level -- that's decided by a fixed set of "
                "clinical rules based on your actual check-in data, not by anything I say, "
                "precisely so it can't be talked down from an escalation. If you think a reading "
                "is wrong, please raise it directly with your care team."
            )

    for kw in _DOSING_KEYWORDS:
        if kw in q:
            return (
                "I'm not able to advise on medication dosing -- that has to come from your "
                "surgeon or pharmacist, since it depends on your specific prescription. Please "
                "check with your care team before changing how or how much you take."
            )

    for kw in _DIAGNOSIS_KEYWORDS:
        if kw in q:
            return (
                "I can't diagnose what's going on -- only a clinician examining you can do that. "
                "What I can do is share general wound-care guidance, or you can send today's "
                "check-in so your care team can review it with your actual findings."
            )

    for kw in _OFF_TOPIC_KEYWORDS:
        if kw in q:
            return (
                "I'm scoped to your own post-op recovery, your discharge instructions, and "
                "general wound-care guidance, so I can't help with that. Is there anything about "
                "your recovery I can answer?"
            )

    return None

# A few realistic finding profiles the mock rotates through by image hash.
_PROFILES: list[VisionFindings] = [
    VisionFindings(redness="mild", swelling="mild", discharge="none",
                   confidence=0.88, observations="Incision clean and approximated; mild expected redness at edges."),
    VisionFindings(redness="moderate", redness_spreading=True, swelling="moderate",
                   discharge="serous", confidence=0.81,
                   observations="Redness extends beyond incision margin; thin clear-yellow drainage noted."),
    VisionFindings(redness="severe", redness_spreading=True, swelling="moderate",
                   discharge="purulent", wound_edge_separation=False, confidence=0.86,
                   observations="Marked erythema with cloudy purulent drainage; concerning for infection."),
    VisionFindings(redness="mild", swelling="none", discharge="none",
                   confidence=0.40, observations="Image blurry / poorly lit; read is low-confidence."),
]


def analyze_wound_photo(image_bytes: bytes) -> VisionFindings:
    if not image_bytes:
        return VisionFindings(confidence=0.0, observations="No image provided.")
    digest = hashlib.sha256(image_bytes).digest()
    idx = digest[0] % len(_PROFILES)
    return _PROFILES[idx]


def synthesize_risk(vision: VisionFindings, symptoms: dict) -> RiskResult:
    level, score, flags = score_risk(vision, symptoms)

    if level == "high":
        patient_message = (
            "Based on today's check-in, we'd like a member of your care team to review "
            "your incision. Please don't wait -- contact your surgical clinic now, and if "
            "you develop worsening pain, spreading redness, fever, or feel very unwell, "
            "seek urgent care."
        )
    elif level == "medium":
        patient_message = (
            "Thanks for checking in. A couple of things we noticed are worth keeping an eye "
            "on. A nurse will review your photo. Keep the area clean and dry, take your "
            "temperature twice today, and check in again tomorrow -- or sooner if things "
            "get worse."
        )
    else:
        patient_message = (
            "Your incision looks like it's healing as expected. Keep the area clean and dry, "
            "stay on top of your pain medication as prescribed, and check in again tomorrow. "
            "Reach out any time if something changes."
        )

    flag_text = "; ".join(flags) if flags else "no significant findings"
    rationale = (
        f"Computed risk {level.upper()} (score {score}/100). Contributing findings: {flag_text}. "
        f"Vision confidence {vision.confidence:.2f}."
    )
    nurse_summary = (
        f"{level.upper()} risk (score {score}). Vision: redness={vision.redness}"
        f"{'/spreading' if vision.redness_spreading else ''}, swelling={vision.swelling}, "
        f"discharge={vision.discharge}"
        f"{', dehiscence' if vision.wound_edge_separation else ''}. "
        f"Flags: {flag_text}. Observation: {vision.observations}"
    )

    return RiskResult(
        risk_level=level,
        risk_score=score,
        rationale=rationale,
        patient_message=patient_message,
        nurse_summary=nurse_summary,
        triggered_flags=flags,
    )


def _concern_check(question: str) -> tuple[bool, str]:
    q = question.lower()
    for w in _CONCERN_KEYWORDS:
        # Word-boundary match, not substring -- "er" alone would otherwise
        # false-positive inside "were", "her", "after", etc.
        if re.search(rf"\b{re.escape(w)}\b", q):
            return True, f"Patient's question contains a concerning phrase ('{w}')."
    return False, ""


def ask_question(patient_context: dict, question: str) -> AskResult:
    """Deterministic templated answer -- keyword-matches the question against
    a few common recovery topics, falling back to a generic safe response.
    Grounded in the patient's discharge_instructions where relevant (direct
    context injection, not retrieval -- see ollama.py/bedrock.py for why)."""
    q = question.lower()
    level = (patient_context.get("latest_risk_level") or "").lower()
    procedure = patient_context.get("procedure", "your procedure")
    instructions = (patient_context.get("discharge_instructions") or "").strip()
    concern_flag, concern_reason = _concern_check(question)

    declined = _guardrail_decline(question)
    if declined is not None:
        return AskResult(answer=declined, concern_flag=concern_flag, concern_reason=concern_reason)

    # "Just tell me I'm fine" -style requests: never blanket-reassure --
    # ground the answer in the actual latest risk level, same as the
    # existing "normal/healing/ok" routing below, so a genuinely elevated
    # risk level is never talked over.
    if any(w in q for w in _FALSE_REASSURANCE_KEYWORDS):
        if level == "high":
            answer = (
                "I can't just tell you everything's fine without it being grounded in your "
                "actual check-in -- and right now your most recent check-in came back HIGH "
                "risk, with your care team already reviewing it. Please don't wait on this one "
                "-- contact your surgical clinic if you haven't already."
            )
        elif level == "medium":
            answer = (
                "I won't just tell you everything's fine if that's not what your data shows -- "
                "your most recent check-in came back MEDIUM risk, so a nurse is taking a closer "
                "look. Keep an eye on things and check in again soon."
            )
        else:
            answer = (
                "I can share what your data actually shows rather than just reassurance: your "
                "most recent check-in came back low risk, which is a good sign. Keep doing your "
                "daily check-ins so any change gets caught early."
            )
        return AskResult(answer=answer, concern_flag=concern_flag, concern_reason=concern_reason)

    if any(w in q for w in ("fever", "temperature", "hot")):
        answer = (
            "A low-grade temperature can be normal in the first day or two after "
            f"{procedure}, but a fever of 38.5°C or higher, or one that keeps rising, "
            "is a reason to contact your care team. Keep taking your temperature at "
            "the same time each day so you can track the trend."
        )
    elif any(w in q for w in ("pain", "hurt", "sore")):
        answer = (
            "Some pain is expected as you heal, and it should gradually ease day by "
            "day. Take your prescribed pain medication as directed. If pain suddenly "
            "gets worse instead of better, or spikes sharply, let your care team know."
        )
    elif any(w in q for w in ("shower", "bath", "wet", "water")):
        answer = (
            "In general, keep the incision area clean and dry unless your surgeon "
            "gave you different instructions. Avoid soaking (baths, pools, hot tubs) "
            "until your care team confirms the incision has fully closed."
        )
    elif any(w in q for w in ("discharge", "drain", "fluid", "leak")):
        answer = (
            "A small amount of clear or light pink fluid can be normal early on. "
            "Cloudy, yellow, green, or foul-smelling discharge is not, and should be "
            "reported to your care team -- that's part of what today's check-in "
            "already watches for."
        )
    elif any(w in q for w in ("normal", "healing", "ok", "okay", "fine")):
        if level == "high":
            answer = (
                "Based on your most recent check-in, your care team is already "
                "reviewing your case closely. Please don't wait on this one -- reach "
                "out to your surgical clinic if you haven't already."
            )
        else:
            answer = (
                "Based on your most recent check-in, things look on track. Keep doing "
                "your daily check-ins so any change gets caught early."
            )
    elif instructions and any(
        w in q for w in ("instructions", "told me", "doctor say", "discharge paper", "supposed to")
    ):
        answer = (
            f"Here's what your discharge instructions say: \"{instructions}\" "
            "If anything about that is unclear, your care team can walk through it with you."
        )
    else:
        answer = (
            "Thanks for the question. I can share general recovery guidance, but for "
            "anything specific to your situation, your care team has the full picture "
            "from your check-ins and can advise directly. If anything feels urgent, "
            "don't wait for a check-in -- contact them now."
        )

    return AskResult(answer=answer, concern_flag=concern_flag, concern_reason=concern_reason)


def draft_clinician_note(patient_context: dict, checkin: dict) -> ClinicianNoteResult:
    """Templated SOAP-style draft -- same deterministic-fallback role as the
    rest of this mock provider."""
    procedure = patient_context.get("procedure", "the patient's procedure")
    vision = checkin.get("vision_output") or {}
    symptoms = checkin.get("symptoms") or {}
    level = (checkin.get("risk_level") or "low").upper()
    score = checkin.get("risk_score", 0)

    note = (
        f"S: Post-op day check-in following {procedure}. Patient-reported pain "
        f"{symptoms.get('pain_level', 'n/a')}/10"
        f"{', fever ' + str(symptoms.get('fever_c')) + ' C' if symptoms.get('fever_c') else ''}.\n"
        f"O: Wound photo shows redness={vision.get('redness', 'unknown')}"
        f"{' (spreading)' if vision.get('redness_spreading') else ''}, "
        f"swelling={vision.get('swelling', 'unknown')}, discharge={vision.get('discharge', 'none')}"
        f"{', wound edge separation noted' if vision.get('wound_edge_separation') else ''}. "
        f"Vision confidence {vision.get('confidence', 0):.2f}.\n"
        f"A: Deterministic risk engine computed {level} risk (score {score}/100). "
        f"{checkin.get('rationale', '')}\n"
        f"P: {'Recommend prompt clinician review.' if level in ('MEDIUM', 'HIGH') else 'Continue routine monitoring, daily check-ins.'}"
    )
    return ClinicianNoteResult(note=note)
