# Post-Op Recovery Assistant — Confluence Technical Docs (Draft)

**Interon GenAI Hackathon 2026 · Team-03 · Theme: AI for Healthcare Innovation**

> Draft for the required Confluence technical documentation deliverable. Content is
> pulled from [README.md](../README.md) and [CLAUDE.md](../CLAUDE.md) and restructured
> into the sections required by the participant guide. Fill in the `TODO` markers
> before final submission (deployment URL/creds, screenshots, challenges log).

---

## 1. Problem Statement

Patients recovering from surgery are sent home with limited monitoring between
follow-up visits. Early signs of a **surgical site infection (SSI)** — spreading
redness, discharge, wound separation, fever — are often missed until they escalate
into a readmission, which is costly for the health system and dangerous for the
patient. There is no low-friction way for a patient to report daily wound status
and have it triaged automatically, and no simple way for a nurse to see which of
their post-op patients need attention *today* versus which are healing normally.

This project targets that gap: a **daily photo + symptom check-in** that gets
triaged automatically, with only elevated-risk cases surfaced to a human.

## 2. Solution Overview

Patients complete a **daily check-in**: a photo of their incision plus a short
symptom form (pain level, temperature, discharge, spreading redness). The system:

1. Reads the photo with a **vision model** to extract structured wound findings.
2. Runs those findings plus the symptom form through a **deterministic risk
   engine** to decide low / medium / high risk.
3. Uses a **reasoning LLM** to write a plain-language message back to the patient
   and a concise clinical summary for the nurse.
4. **Low risk** → the patient gets reassurance and self-care guidance.
   **Medium/high risk** → an alert is raised on a **nurse dashboard**, showing the
   photo, symptom history, risk score, and rationale, sorted highest-risk first.

The dashboard also shows a **photo timeline per patient**, so a nurse can see
redness trending up or down over several days at a glance — the demo's strongest
visual for showing deterioration (or recovery) over time.

## 3. System Architecture

```
                     ┌─────────────────────┐
   Patient (React) ─▶│  POST /checkins      │
   photo + symptoms  │  (FastAPI)           │
                     └──────────┬───────────┘
                                ▼
                     ┌─────────────────────┐
                     │  process_checkin()   │  services.py
                     │  1. vision layer      │──▶ analyze_wound_photo()
                     │  2. risk engine        │──▶ score_risk() (deterministic)
                     │  3. reasoning layer     │──▶ synthesize_risk()
                     │  4. persist + escalate  │
                     └──────────┬───────────┘
                                ▼
                     ┌─────────────────────┐
                     │  Postgres / SQLite    │  patients, checkins, alerts
                     └──────────┬───────────┘
                                ▼
                     ┌─────────────────────┐
   Nurse (React) ◀───│  GET /patients,       │
   dashboard          │  /alerts, /checkins   │
                     └─────────────────────┘
```

Model calls are isolated behind two functions in `backend/app/models_ai/`
(`analyze_wound_photo`, `synthesize_risk`) — this is the **only** place in the
codebase that knows which model provider is active. Swapping providers
(`MODEL_PROVIDER=mock|ollama|bedrock`) never touches the API, DB, or frontend.

## 4. Technology Stack

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React + Vite | Patient check-in view + nurse dashboard, role-switch mock auth |
| Backend | FastAPI (Python) | REST API, see [Section 7](#7-apis) |
| Database | PostgreSQL via SQLAlchemy ORM | SQLite fallback for zero-setup local runs |
| Storage | Local `uploads/` directory | S3 planned once deployed to AWS (not yet wired) |
| Local models | [Ollama](https://ollama.com) — `qwen2.5vl:7b` (vision), `qwen3:8b` (reasoning) | Free, local-first, avoids cloud billing risk |
| Cloud models | AWS Bedrock — Anthropic Claude Haiku 4.5, via **boto3** | `bedrock-runtime` `InvokeModel` API; wired, not yet exercised against live AWS (pending organizer IAM/SSO access — see [Section 9](#9-challenges)) |
| Testing | pytest | Deterministic risk-engine tests + Bedrock provider tests with a mocked boto3 client |
| Deployment target | AWS (Elastic Beanstalk or single EC2) | See [Section 8](#8-deployment-guide) |

## 5. AI Architecture

### The two-model pipeline

This is a genuine multi-model architecture — not one API called twice:

- **Vision layer** (`analyze_wound_photo`) — a vision-capable model reads the
  wound photo and returns structured findings: redness severity, whether
  redness is spreading, swelling severity, discharge type (none/serous/
  purulent), wound-edge separation (dehiscence), and a confidence score.
- **Risk engine** (`backend/app/risk.py`, `score_risk()`) — a deterministic,
  auditable rule engine, **not an LLM**, decides low/medium/high. See
  [Section 5.1](#51-risk-escalation-thresholds) for the exact rules.
- **Reasoning layer** (`synthesize_risk`) — an LLM takes the vision findings,
  the symptom form, and the *already-decided* risk level, and writes the
  clinician-facing rationale plus the patient- and nurse-facing messages. It
  cannot change the risk level — that key is never read from its output.

### Why the risk decision is not left to the LLM

In a patient-safety context, a hallucinated risk level is a clinical hazard: an
LLM could be prompted or drift into under- or over-triaging a case with no
audit trail for why. Keeping the low/medium/high decision in an explicit rule
engine means it is:

- **Transparent** — every contributing rule and point value is documented.
- **Testable** — see `backend/tests/test_risk.py`, covering every band and
  every force rule.
- **Deterministic** — identical inputs always produce the identical decision,
  regardless of which model provider is active or whether a model call fails.

This tradeoff is deliberate and is called out explicitly for the AI Usage
Disclosure slide and for judge Q&A on Technical Architecture / AI Utilization.

### 5.1 Risk-escalation thresholds

Full implementation: [`backend/app/risk.py`](../backend/app/risk.py).

| | Rule |
|---|---|
| Score bands | low `0–29` · medium `30–59` · high `60–100` |
| Force **HIGH** | purulent discharge (pus) in photo · wound dehiscence · fever ≥ 38.5 °C |
| Force **MEDIUM** | spreading redness (photo or patient-reported) · fever 38.0–38.4 °C · pain ≥ 7/10 · serous discharge + moderate-or-worse redness |
| Low-confidence guard | vision confidence < 0.45 on a computed "low" read → bumped to medium, so a nurse reviews an unreliable image read rather than the patient being auto-reassured |

### 5.2 Swappable providers

| Provider | What it is | Status |
|---|---|---|
| `mock` | Deterministic stub, zero external dependencies | Default — works today, used for the demo baseline |
| `ollama` | Local open-weight models (`qwen2.5vl:7b` vision, `qwen3:8b` reasoning) via HTTP | Wired, needs Ollama running locally |
| `bedrock` | AWS Bedrock-hosted Claude Haiku 4.5, via boto3 | Wired and unit-tested against a mocked client; not yet run against live AWS — blocked on IAM/SSO credentials from organizers |

Every provider implements the same two functions and the same graceful-
degradation contract: if a model call fails or returns malformed output, it
falls back to the deterministic `mock` provider's text rather than breaking
the check-in flow, while the risk *decision* stays identical because it never
depended on the LLM in the first place.

Third-party libraries/APIs used in this layer: **boto3** (AWS SDK, Bedrock
`bedrock-runtime.invoke_model`), **httpx** (Ollama's local HTTP API),
Anthropic **Claude Haiku 4.5** (via Bedrock), and the Ollama-hosted **Qwen2.5-VL**
/ **Qwen3** open-weight models.

## 6. Database Design

SQLAlchemy ORM models, defined in [`backend/app/models.py`](../backend/app/models.py).

**`patients`**
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| name | string | |
| procedure | string | e.g. "Cesarean section" |
| surgery_date | datetime | |
| created_at | datetime | |

**`checkins`** — one row per daily check-in
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| patient_id | FK → patients | |
| photo_url | string, nullable | served from `/uploads` |
| symptoms | JSON | raw patient-submitted form (pain_level, fever_c, discharge_reported, redness_spreading_reported, notes) |
| vision_output | JSON | structured `VisionFindings` from the vision layer |
| risk_level | string | `low` \| `medium` \| `high` |
| risk_score | int | 0–100, from `score_risk()` |
| rationale | text | clinician-facing explanation |
| patient_message | text | plain-language patient guidance |
| nurse_summary | text | concise triage summary |
| created_at | datetime | |

**`alerts`** — created when a checkin resolves to medium/high risk
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| checkin_id | FK → checkins | |
| patient_id | FK → patients | |
| risk_level | string | |
| status | string | `open` \| `acknowledged` |
| created_at | datetime | |

Relationships: a `Patient` has many `Checkin`s (ordered by `created_at`, drives
the photo-timeline view); a `Checkin` has at most one `Alert`.

## 7. APIs

FastAPI app, defined in [`backend/app/main.py`](../backend/app/main.py). Interactive
docs available at `/docs` when the backend is running.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health check + currently active `model_provider` |
| GET | `/api/patients` | Nurse dashboard list, sorted highest-risk first |
| GET | `/api/patients/{id}` | Single patient detail |
| GET | `/api/patients/{id}/checkins` | Full check-in timeline for a patient (oldest first, drives the trend view) |
| POST | `/api/patients/{id}/checkins` | Patient submits a check-in (multipart: photo + JSON symptom form) → runs the full vision → risk → reasoning pipeline |
| GET | `/api/alerts` | List alerts, optional `?status=` filter |
| POST | `/api/alerts/{id}/acknowledge` | Nurse marks an alert as acknowledged |

Auth: mock only (no real login system) — a role toggle (Patient/Nurse) in the
frontend, per MVP scope for the hackathon timebox.

## 8. Deployment Guide

**Local (fastest path, no Docker/Ollama):** SQLite + `mock` provider — see
`README.md` "Quick start" section for exact commands.

**Local with Postgres:** `docker compose up -d db`, then point `DATABASE_URL`
at it via `backend/.env` (see `backend/.env.example`).

**Local with real models:**
- Ollama: `ollama pull qwen2.5vl:7b && ollama pull qwen3:8b`, set
  `MODEL_PROVIDER=ollama`.
- Bedrock: set `MODEL_PROVIDER=bedrock`, `AWS_REGION`, `BEDROCK_MODEL_ID` in
  `.env`; AWS credentials are picked up from the standard boto3 chain
  (`AWS_PROFILE` env var, `~/.aws/credentials`, or SSO) — **no keys go in
  `.env`**. Also requires Bedrock model access for Claude Haiku 4.5 to be
  enabled on the `hackathon-team03` account in `us-east-2`.

**AWS deployment (target):** single EC2 instance in `us-east-2` (Ohio),
account `hackathon-team03`, running the full Dockerized stack via
`docker compose`. Bootstrap script and exact steps are documented in
[README.md § Deployment](../README.md#deployment) and
[`deploy/ec2-user-data.sh`](../deploy/ec2-user-data.sh) — written and ready to
run once AWS access lands. `TODO`: deployment URL, login credentials, and
confirmation this was actually run against the real account — do not
fabricate these ahead of an actual deploy.

## 9. Challenges

- **AWS IAM access blocked on the org-managed hackathon account.** The
  `hackathon-team03` AWS account is centrally managed by the event
  organizers, not self-service. `iam:CreateAccessKey` returns an explicit
  deny for team members, so the usual "just create an access key" path is
  not available. The Bedrock provider (code + full unit test suite, all
  mocked at the boto3 client level) was built and verified without live
  credentials, and the rest of the codebase — deployment scaffolding,
  Ollama fallback verification, this documentation — was deliberately
  sequenced to not block on AWS access. Resolution path being worked with
  organizers: either an IAM Identity Center (SSO) permission set assigned to
  the team, temporary credentials issued directly, or CloudShell/console
  access with an attached role that has `bedrock:InvokeModel`. Whichever
  lands first determines whether the demo runs Bedrock live or falls back to
  Ollama — see the Ollama fallback verification in `backend/tests/test_ollama.py`
  and the README's "Running with real local models (Ollama)" section, which
  exists specifically so this blocker doesn't block the demo itself.
- **Keeping risk decisions out of the LLM's hands.** Required deliberately
  separating "structured extraction + language generation" (LLM's job) from
  "the actual triage decision" (deterministic rule engine) — see
  [Section 5](#5-ai-architecture). This adds a small amount of orchestration
  complexity (the risk level has to be computed *before* the LLM prompt is
  built, then passed in as a constraint rather than asked for) but was judged
  worth it for a patient-safety use case. `TODO`: note here if this tradeoff
  came up in judge Q&A and how it was received.
- `TODO`: add other challenges encountered during the remaining dev time
  (live Bedrock behavior once credentials land, actual EC2 deploy issues,
  model quality differences observed between Ollama and Bedrock, etc.).

## 10. Future Enhancements

- Move wound-photo storage to **S3** instead of the current local
  `uploads/` Docker volume — needed for any multi-instance or ephemeral
  deployment, and the natural next step once Bedrock access (same AWS
  account) is confirmed.
- Real authentication/authorization in place of the mock role toggle,
  including proper patient/nurse account separation and audit logging of who
  acknowledged which alert.
- **Structured logging / observability**: currently there's no centralized
  logging of model-call failures (e.g. Bedrock throttling, Ollama connection
  errors) beyond the inline `[provider unavailable: ...]` text baked into the
  degraded response. Worth moving to structured logs (and, on AWS, CloudWatch)
  so degraded-provider events are visible without reading patient-facing text.
- Expand the vision layer's structured findings (e.g. wound size/area
  estimate over time, not just categorical severity) for a richer trend view.
- Configurable per-patient or per-procedure risk thresholds, informed by
  clinician feedback rather than one fixed rule set.
- Push notifications / SMS to nurses for high-risk alerts instead of relying
  on someone checking the dashboard.
- A/B comparison harness between the Ollama and Bedrock providers on the same
  seeded photos, to quantify vision-quality differences before committing to
  one backend for production.

---

*TODO before final submission: fill in deployment URL/credentials, verify all
`TODO` markers above are resolved, and cross-check this draft against the
current README.md / CLAUDE.md for drift before copying into Confluence.*
