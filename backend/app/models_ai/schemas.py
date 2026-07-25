"""Typed contracts returned by the model layer.

These shapes are provider-agnostic: the mock provider, the Ollama provider,
and any future cloud provider (Bedrock, Claude) must all populate these.
Keeping the contract here is what makes the backend swappable.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

Severity = Literal["none", "mild", "moderate", "severe"]
Discharge = Literal["none", "serous", "purulent"]
RiskLevel = Literal["low", "medium", "high"]


@dataclass
class VisionFindings:
    """Structured output of the vision layer (analyze_wound_photo)."""

    redness: Severity = "none"
    redness_spreading: bool = False
    swelling: Severity = "none"
    discharge: Discharge = "none"          # purulent (pus) is the concerning one
    wound_edge_separation: bool = False    # dehiscence
    confidence: float = 0.0                # 0-1, model's confidence in the read
    observations: str = ""                 # free-text notes for the nurse

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> VisionFindings:
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in allowed})


@dataclass
class RiskResult:
    """Output of the reasoning/orchestration layer (synthesize_risk)."""

    risk_level: RiskLevel = "low"
    risk_score: int = 0                    # 0-100
    rationale: str = ""                    # why this level (clinician-facing)
    patient_message: str = ""              # plain-language guidance for the patient
    nurse_summary: str = ""                # concise summary for the nurse dashboard
    triggered_flags: list[str] = field(default_factory=list)  # which rules fired

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AskResult:
    """Output of the Q&A layer (ask_question).

    concern_flag/concern_reason are the LLM's own read of whether a patient's
    question itself signals something a nurse should see -- but, same
    philosophy as RiskResult.risk_level, the LLM's opinion never *acts* on
    its own. concern_flag only ever results in a deterministic nurse
    notification (see main.py's ask endpoint); it is never read as, and
    never overrides, the risk_level/priority computed by risk.py or
    followup.py.
    """

    answer: str = ""
    concern_flag: bool = False
    concern_reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ClinicianNoteResult:
    """Output of draft_clinician_note -- an AI-drafted SOAP-style note a
    nurse can review/edit before sending to the attending doctor. Language
    only, same philosophy as RiskResult: the risk_level it references is
    already decided by risk.py and is never re-derived or overridden here."""

    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)
