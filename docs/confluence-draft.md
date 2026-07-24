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
| Cloud models | AWS Bedrock — Anthropic Claude Haiku 4.5, via **boto3** | `bedrock-runtime` `InvokeModel` API; exercised against live AWS — auth/SDK calls succeed, `InvokeModel` still blocked on a scoped IAM grant (inference-profile ARN, not foundation-model ARN — see [Section 10](#10-challenges)) |
| Serving/proxy | **nginx** (frontend container) | Serves the built React app and reverse-proxies `/api` and `/uploads` to the backend container — see `frontend/nginx.conf` |
| Containerization | **Docker** + Docker Compose | 3 services: `db`, `backend`, `frontend` — see `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` |
| Testing | pytest | Deterministic risk-engine tests + all three model providers, each with mocked network/SDK calls |
| Deployment target | AWS, single EC2 instance | See [Section 9](#9-deployment-guide) |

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
| `bedrock` | AWS Bedrock-hosted Claude Haiku 4.5, via boto3 | Wired and unit-tested against a mocked client; run twice against live AWS — credentials/auth work, `InvokeModel` still denied, now scoped to a specific missing inference-profile grant (see §10) |

Every provider implements the same two functions and the same graceful-
degradation contract: if a model call fails or returns malformed output, it
falls back to the deterministic `mock` provider's text rather than breaking
the check-in flow, while the risk *decision* stays identical because it never
depended on the LLM in the first place.

Third-party libraries/APIs used in this layer: **boto3** (AWS SDK, Bedrock
`bedrock-runtime.invoke_model`), **httpx** (Ollama's local HTTP API),
Anthropic **Claude Haiku 4.5** (via Bedrock), and the Ollama-hosted **Qwen2.5-VL**
/ **Qwen3** open-weight models.

### 5.3 Key design decisions (summary)

Consolidated from throughout this section, for a single reference point:

| Decision | Rationale |
|---|---|
| Risk level decided by deterministic code, never the LLM | Patient-safety: a hallucinated risk level is a clinical hazard (§5) |
| Vision + reasoning behind two swappable functions, one interface | Lets `MODEL_PROVIDER` change (mock/ollama/bedrock) without touching app/DB/frontend code |
| Start with `mock`, then `ollama`, before `bedrock` | Avoided cloud-billing risk while AWS account/IAM access was unconfirmed |
| Claude Haiku 4.5 (single multimodal model) for both layers in production | One model call type to operate/monitor instead of two separate model deployments, once the inference-profile IAM grant lands |
| Every provider degrades to deterministic mock text on failure | Check-in flow — and the demo — never hard-fails on a model-call error |
| EC2 + Docker Compose over Elastic Beanstalk | Maps directly onto the existing 3-service compose file with no extra `Dockerrun.aws.json` translation layer, given the timebox |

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

## 8. Setup Instructions

Full detail (exact commands, prerequisites, verified versions) lives in
`README.md` — this is the short version for a reader who just needs to get
the app running.

**Fastest path (no Docker, no Ollama, no AWS):**
1. `cd backend && pip install -r requirements.txt`
2. Set `DATABASE_URL=sqlite:///./postop.sqlite3` and `MODEL_PROVIDER=mock`
3. `python -m app.seed` (seeds 5 synthetic patients)
4. `uvicorn app.main:app --port 8000 --reload`
5. `cd frontend && npm install && npm run dev` → http://localhost:5173

**Full stack via Docker Compose** (closest to the real deployment): `docker
compose up --build` from the repo root, then
`docker compose exec backend python -m app.seed`. Frontend on
http://localhost, backend on http://localhost:8000. See
`README.md § Running the full stack with Docker Compose`.

**Switching model providers** is a single env var (`MODEL_PROVIDER=mock` /
`ollama` / `bedrock`) — see `README.md`'s per-provider "Running with ..."
sections for the exact setup each one needs (Ollama models to pull; Bedrock
env vars + AWS credential chain).

**Requirements:** Python 3.11+, Node 18+ (verified on Python 3.14 / Node 26);
Docker + Docker Compose for the containerized path.

## 9. Deployment Guide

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

## 10. Challenges

- **AWS IAM access blocked on the org-managed hackathon account — narrowed to
  a specific missing permission.** The `hackathon-team03` AWS account is
  centrally managed by the event organizers, not self-service;
  `iam:CreateAccessKey` returns an explicit deny for team members, so
  credentials had to be issued rather than self-created. Once credentials
  were issued and usable (`boto3` authenticates fine — `sts:GetCallerIdentity`
  and general SDK calls succeed), a live end-to-end test against the deployed
  backend (`MODEL_PROVIDER=bedrock`) isolated the remaining blocker precisely:
  every `InvokeModel` call fails with

  ```
  AccessDeniedException: User: arn:aws:iam::397753625517:user/hackathon-team03
  is not authorized to perform: bedrock:InvokeModel on resource:
  arn:aws:bedrock:us-east-2:397753625517:inference-profile/us.anthropic.claude-haiku-4-5-20251001-v1:0
  because no identity-based policy allows the bedrock:InvokeModel action
  ```

  This is *not* a credentials problem — it's a missing IAM policy on that
  identity. The app's `try/except` degrade-to-mock design (see
  [Section 5](#5-ai-architecture)) meant the check-in flow kept returning 200s
  with plausible-looking output throughout, with the real error only visible
  inline in `vision_output.observations` / `rationale` — worth calling out on
  the AI Usage Disclosure slide as a case where graceful degradation nearly
  masked a real integration bug.

  A minimal policy request has been prepared for organizers at
  [`deploy/bedrock-invoke-policy.json`](../deploy/bedrock-invoke-policy.json):
  `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on the
  `us.anthropic.claude-haiku-4-5-20251001-v1:0` inference-profile ARN above.

  **Update — two IAM fixes attempted so far, still blocked, but the
  diagnosis has narrowed to a specific, well-understood cause.** The first
  organizer-applied fix denied `InvokeModel` entirely (no scoped resource
  matched at all). The second fix scoped the grant to a **foundation-model**
  resource ARN (`arn:aws:bedrock:us-east-2::foundation-model/...`) — but a
  cross-region inference profile is a *distinct resource type* in Bedrock's
  permission model from the foundation model it routes to, with its own ARN
  (`arn:aws:bedrock:us-east-2:397753625517:inference-profile/us.anthropic.claude-haiku-4-5-20251001-v1:0`).
  Granting `InvokeModel` on the foundation-model ARN does not implicitly
  grant it on the inference-profile ARN, and Claude Haiku 4.5 in `us-east-2`
  can only be invoked *through* the `us.`-prefixed cross-region profile, not
  by calling the foundation model directly — so the second fix, while a step
  in the right direction, targeted the wrong resource type for how this
  specific model is exposed in this region. A live end-to-end retest
  (`MODEL_PROVIDER=bedrock` against the deployed backend, real check-in POST)
  confirmed this precisely: the exact same `AccessDeniedException`,
  now naming the inference-profile ARN specifically as the unauthorized
  resource, not the foundation-model ARN from the first attempt. This is a
  genuine, if subtle, AWS IAM distinction — not a re-run of the same
  unresolved problem — and the fix is narrow: add `bedrock:InvokeModel` (and
  `InvokeModelWithResponseStream`) scoped to that inference-profile ARN specifically.
  Whichever lands first between this grant and the demo determines whether
  the demo runs Bedrock live or falls back to Ollama — see the Ollama
  fallback verification in `backend/tests/test_ollama.py` and the README's
  "Running with real local models (Ollama)" section, which exists
  specifically so this blocker doesn't block the demo itself.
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

## 11. Future Enhancements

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

## 12. AI Usage Summary

This section is the Confluence-upload-ready summary of AI usage on this
project — distinct from the teammate-owned presentation slide's AI Usage
Disclosure, and distinct from [Section 5](#5-ai-architecture)'s technical
architecture writeup. Two separate categories of AI use:

### Runtime AI (what the deployed app itself calls)

A two-layer pipeline (vision extraction, then reasoning/language generation)
behind a swappable provider interface:

- **Intended production:** AWS Bedrock, **Anthropic Claude Haiku 4.5** — a
  single multimodal model handles both the vision-extraction call and the
  reasoning call, via `boto3`. Run twice against live AWS — auth/SDK calls
  succeed, `InvokeModel` still denied pending a scoped inference-profile IAM
  grant (see §10).
- **Local dev / live-demo fallback:** self-hosted **Ollama**, running
  `qwen2.5vl:7b` (vision) and `qwen3:8b` (reasoning) as two separate
  open-weight models.
- **Deterministic `mock` provider:** no AI model at all — used as the
  zero-dependency default and as every provider's failure-fallback target.
- **Explicitly not AI:** the low/medium/high risk decision itself
  (`backend/app/risk.py`) — a hard-coded, testable rule engine. This is the
  single most important AI-usage fact for judges: the AI extracts and
  writes, it does not decide.

### Development tool: Claude Code

Significant parts of this codebase were built with **Claude Code**
(Anthropic's CLI coding agent), used interactively throughout the hackathon
for: implementing the Bedrock and Ollama provider modules and their pytest
suites (with AWS/Ollama calls mocked so tests run without live
credentials/servers), the Docker/Compose/EC2 deployment scaffolding, and this
documentation set. Work was explicitly scoped each session to what didn't
require live AWS access, since IAM/SSO credentials were pending from
organizers throughout — see §10.

### Lessons learned so far

- Keeping the safety-critical decision (risk level) *outside* any LLM call,
  structurally rather than just by prompt instruction, was worth the small
  added orchestration cost — see the LLM-can't-override-risk-level test in
  `backend/tests/test_bedrock.py`.
- Designing the provider interface (`analyze_wound_photo` /
  `synthesize_risk`) before writing any specific provider paid off directly:
  adding Bedrock as a third provider next to mock/Ollama took no changes to
  the interface, app logic, DB, or frontend.
- Building and testing the Bedrock integration against a *mocked* boto3
  client (rather than waiting for live AWS access) meant the AWS IAM
  blocker cost zero implementation time, even though it's still blocking
  the live demo path.

---

*TODO before final submission: fill in deployment URL/credentials, verify all
`TODO` markers above are resolved, and cross-check this draft against the
current README.md / CLAUDE.md for drift before copying into Confluence.*
