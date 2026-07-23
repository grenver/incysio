"""AI model layer.

The ONLY place in the codebase that knows which model provider is used.
App logic, DB, and frontend depend solely on the two public functions:

    analyze_wound_photo(image_bytes) -> VisionFindings
    synthesize_risk(vision, symptoms) -> RiskResult

Swap MODEL_PROVIDER (mock | ollama | future: bedrock) without touching
anything outside this package.
"""
from .interface import analyze_wound_photo, synthesize_risk  # noqa: F401
