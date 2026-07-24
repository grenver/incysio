"""AI model layer.

The ONLY place in the codebase that knows which model provider is used.
App logic, DB, and frontend depend solely on the three public functions:

    analyze_wound_photo(image_bytes) -> VisionFindings
    synthesize_risk(vision, symptoms) -> RiskResult
    ask_question(patient_context, question) -> str

Swap MODEL_PROVIDER (mock | ollama | bedrock) without touching anything
outside this package.
"""
from .interface import analyze_wound_photo, ask_question, synthesize_risk  # noqa: F401
