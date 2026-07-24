# AI Usage & Design Decisions (living doc)

Feeds the **required AI Usage Disclosure slide** and
[docs/TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md). Add to this as
we build — don't reconstruct it at the deadline.

## How AI is used *inside the product* (the two-model story)

1. **Vision layer** — a vision-capable model (`qwen2.5vl:7b` via Ollama, mock by
   default) reads the wound photo and returns **structured findings**: redness
   severity, whether redness is spreading, swelling, discharge type
   (none/serous/purulent), wound-edge separation, and a confidence score.
2. **Reasoning layer** — an LLM (`qwen3:8b` via Ollama) writes the clinician
   rationale and the plain-language patient message + nurse summary.
3. **Deterministic risk engine** (not an LLM) — makes the actual low/medium/high
   escalation decision from explicit, documented thresholds.

**Why the split:** in a patient-safety context, a hallucinated risk level is a
clinical hazard. We let the models do extraction and language, and keep the
*decision* transparent, testable, and identical every run. This is a
deliberately stronger safety posture than an "LLM decides everything" design —
and a strong Q&A talking point.

**Genuine multi-model architecture** — vision model + reasoning model +
rule engine, behind a two-function interface, provider-swappable via one env var.

## How AI (Claude Code) assisted us *building* it

- Scaffolded the full FastAPI + React + SQLAlchemy project.
- Designed the swappable `models_ai` interface so mock → Ollama → Bedrock is a
  one-file change.
- Authored the documented risk-threshold engine.
- Generated synthetic, clearly-labelled placeholder wound images (no real
  patient data) with a redness tint that trends across days for the demo.

_(Capture 2–3 representative prompts/workflows here as we go for the slide.)_

## Key decisions log

| Decision | Rationale |
|---|---|
| Deterministic risk engine, not LLM-decided risk | Patient safety; auditable; testable; reproducible |
| Model calls behind 2 functions | Swap local ↔ cloud without touching app/DB/frontend |
| Local-first (Ollama) + mock default | Zero cloud-billing risk while org billing unconfirmed |
| psycopg3 (not psycopg2) | Python 3.14 has no psycopg2 wheel; psycopg3 ships one |
| SQLite fallback alongside Postgres | Zero-setup smoke tests / demo resilience |
| Ollama provider degrades to mock on failure | Check-in flow never breaks mid-demo |

## Open questions / to confirm

- [ ] **AWS billing status** with organizers — gates any paid cloud model API
      (Bedrock/Claude) and AWS deployment. Do **not** wire paid APIs without
      explicit go-ahead.
- [ ] Deployment target: Elastic Beanstalk vs single EC2 (once billing OK).
- [ ] Whether to swap vision to Bedrock `qwen.qwen3-vl-235b...` for demo quality.
- [ ] Nurse "acknowledge alert" is wired in the API but not yet surfaced as a
      button in the dashboard UI — add if time allows.
