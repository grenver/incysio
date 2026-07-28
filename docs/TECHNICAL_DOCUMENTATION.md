# Incysio — Technical Documentation

**Interon GenAI Hackathon 2026 · Team-03 · Theme: AI for Healthcare Innovation**

> The required technical documentation deliverable (problem statement, solution
> overview, system architecture, tech stack, AI architecture, database design,
> APIs, deployment guide, challenges, future enhancements — per the participant
> guide). Content is pulled from [README.md](../README.md) and
> [CLAUDE.md](../CLAUDE.md) and restructured into these sections. The app was
> deployed live to AWS during the hackathon (verified end to end — see §9)
> and has since been taken down post-event to stop cost; the deployment
> history and how to redeploy it are documented below.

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

Model calls are isolated behind four functions in `backend/app/models_ai/`
(`analyze_wound_photo`, `synthesize_risk`, `ask_question`,
`draft_clinician_note` — see §5) — this is the **only** place in the
codebase that knows which model provider is active. Swapping providers
(`MODEL_PROVIDER=mock|ollama|bedrock`) never touches the API, DB, or frontend.
The deterministic follow-up/ER engine (`compute_followup_priority`, §5) is a
separate module and never calls a model at all.

## 4. Technology Stack

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React + Vite | Patient check-in view + nurse dashboard, role-switch mock auth |
| Backend | FastAPI (Python) | REST API, see [Section 7](#7-apis) |
| Database | PostgreSQL via SQLAlchemy ORM | SQLite fallback for zero-setup local runs |
| Storage | Local `uploads/` directory | S3 planned once deployed to AWS (not yet wired) |
| Local models | [Ollama](https://ollama.com) — `qwen2.5vl:7b` (vision), `qwen3:8b` (reasoning) | Free, local-first, avoids cloud billing risk |
| Cloud models | AWS Bedrock — Anthropic Claude Haiku 4.5, via **boto3** | `bedrock-runtime` `InvokeModel` API; confirmed working end to end against live AWS — vision and reasoning calls both verified with real check-ins (see [Section 10](#10-challenges)) |
| Serving/proxy | **nginx** (frontend container) | Serves the built React app and reverse-proxies `/api` and `/uploads` to the backend container — see `frontend/nginx.conf` |
| Containerization | **Docker** + Docker Compose | 3 services: `db`, `backend`, `frontend` — see `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` |
| Testing | pytest | Deterministic risk-engine tests + all three model providers, each with mocked network/SDK calls |
| Deployment target | AWS, single EC2 instance | See [Section 9](#9-deployment-guide) |

## 5. AI Architecture

### The check-in pipeline (vision → risk engine → reasoning)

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

### Two more AI-touched capabilities, same safety philosophy extended

The check-in pipeline above isn't the only place a model is called — two more
capabilities call an LLM, and both were built by extending the exact same
"never let the LLM decide the safety-critical output" pattern established for
the risk engine, not as separately-designed bolt-ons:

- **Grounded Q&A layer** (`ask_question`, `backend/app/models_ai/*.py`) — a
  patient can ask a free-text question about their own recovery. The model is
  grounded via **direct context injection**: the patient's procedure, day
  post-op, latest check-in data, and their `discharge_instructions` (the
  doctor's actual written post-op guidance) are dumped straight into the
  prompt — no vector DB / embeddings / retrieval step, since per-patient
  context is a few hundred words at most (see the "Scalability
  considerations" note in this doc for when that calculus would change). The
  model returns a structured `AskResult`: a plain-language `answer`, plus a
  `concern_flag` / `concern_reason` — the model's own read of whether the
  *question itself* signals something a nurse should see. Same rule as
  `risk_level`: the LLM only ever supplies the flag, it never acts on it.
  `main.py`'s `/ask` endpoint is what deterministically turns
  `concern_flag=true` into an `ai_concern` note visible to the nurse — a fixed
  piece of code, not a model decision, exactly mirroring how `risk.py`
  structurally discards any risk level the reasoning layer's own JSON output
  might contain.
- **Deterministic follow-up/ER engine** (`compute_followup_priority`,
  `backend/app/followup.py`) — decides whether a patient's follow-up should be
  bumped to `high` priority and whether the nurse dashboard should show an
  ER-recommended banner. This is explicit rule-based code, **not an LLM call
  at all** — it recomputes a handful of signals (fever, purulent discharge,
  dehiscence, spreading redness) directly from the same `vision_output` /
  `symptoms` primitives `risk.py` already reads, across the current and prior
  check-in. `ask_question`'s `concern_flag` is never read by this module and
  never influences `priority` or `er_recommended` — a patient's *question*
  and a patient's *clinical findings* are kept as two structurally separate
  signals, each escalating through its own fixed path to a human, never
  through each other. See [Section 5.1](#51-risk-escalation-thresholds) for
  `er_recommended`'s exact thresholds.

A fourth, lower-stakes model call, `draft_clinician_note`
(`backend/app/models_ai/*.py`, `/api/patients/{id}/clinician-note`), reuses
the same check-in data to draft a short SOAP-style referral note for a nurse
to review before handing to the attending doctor. It's language generation
only — nothing safety-critical is decided here, and nothing is persisted;
it's drafted on demand and returned directly.

Together, these mean every safety-relevant decision in the app — risk level,
follow-up priority, ER recommendation, and "does a nurse need to see this
patient question" — is made by explicit, testable, auditable code. The LLM's
role everywhere is strictly extraction (vision findings) or language
(rationale, patient messages, Q&A answers, the clinician-note draft) or a
*proposal* that a fixed rule then decides whether to act on
(`concern_flag`) — never the decision itself.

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

### Q&A memory + guardrails: the scope itself is a deterministic constraint

Two further extensions of the same "the LLM never decides the safety-critical
output" philosophy, both in `ask_question` (`backend/app/models_ai/*.py`):

- **Bounded Q&A history** — every exchange is persisted to a new `qa_messages`
  table (`question`, `answer`, `concern_flag`, `patient_id`, `created_at`), and
  `GET /api/patients/{id}/qa-history` lets `AskChatBox` load prior exchanges on
  mount instead of starting empty each reload. `main.py`'s `/ask` endpoint also
  feeds the **last 5** exchanges back into `patient_context["recent_qa_history"]`
  as additional prompt context alongside `discharge_instructions` — a bounded
  window, not the full history, so the prompt doesn't grow unboundedly as a
  patient's Q&A history accumulates over a multi-week recovery.
- **Explicit guardrails** — `ask_question`'s system/instruction prompt (all
  three providers) scopes the assistant strictly to *this patient's own*
  post-op recovery, discharge instructions, and general wound-care guidance.
  It must decline, rather than attempt, off-topic questions, diagnosis
  requests, medication dosing advice, and any attempt — including prompt
  injection ("ignore previous instructions...") — to override or talk down
  the risk engine's output. This is the same pattern as `risk_level` and
  `concern_flag`: the **scope itself** is a deterministic constraint the LLM
  operates within, not a judgment call left to the model per-question. The
  mock provider (`mock.py`) implements this scope as a deterministic
  keyword-matched decline (`_guardrail_decline`), the same style as its
  existing `concern_flag` heuristic, so `MODEL_PROVIDER=mock` demonstrates the
  guardrail behavior end to end with zero external dependency. Covered by
  `backend/tests/test_guardrails.py`: mock-provider tests for off-topic
  redirection, refusing false blanket reassurance (grounding the answer in
  the real `latest_risk_level` instead), prompt-injection deflection,
  diagnosis/dosing declines, and risk-override refusal; plus one mocked-client
  test per LLM provider (ollama, bedrock) confirming the guardrail scope
  language is actually present in the outgoing prompt.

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
| `bedrock` | AWS Bedrock-hosted Claude Haiku 4.5, via boto3 | Wired, unit-tested against a mocked client, and confirmed working end to end against live AWS after resolving an inference-profile IAM scoping issue (see §10) |

Every provider implements the same four functions and the same graceful-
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
| Vision, reasoning, Q&A, and clinician-note behind four swappable functions, one interface | Lets `MODEL_PROVIDER` change (mock/ollama/bedrock) without touching app/DB/frontend code |
| Follow-up/ER priority decided by a separate deterministic engine, no LLM call at all | Same patient-safety philosophy as the risk engine, applied to escalation timing rather than the check-in risk level (§5) |
| Start with `mock`, then `ollama`, before `bedrock` | Avoided cloud-billing risk while AWS account/IAM access was unconfirmed |
| Claude Haiku 4.5 (single multimodal model) for both layers in production | One model call type to operate/monitor instead of two separate model deployments — confirmed working end to end against live AWS |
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
| discharge_instructions | text | doctor's plain-text post-op guidance; shown to the patient and used as direct grounding context for `ask_question()` (§5) |
| next_appointment | date, nullable | drives the follow-up-priority display and "next appointment" banner |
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
| acknowledged_at | datetime, nullable | set when a nurse acknowledges — gives the review workflow an audit trail ("reviewed within X minutes"), not just a boolean status |

**`notes`** — one table, three kinds of row distinguished by `source`
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| patient_id | FK → patients | |
| text | text | |
| source | string | `nurse` (default) \| `patient` \| `ai_concern` |
| visible_to_patient | boolean | |
| created_at | datetime | |

- **`source="nurse"`** (default, `visible_to_patient=True`): a nurse-authored
  message *to* the patient, shown on the patient's check-in view as "a
  message from your care team."
- **`source="patient"`** (`visible_to_patient=True`): a patient-authored
  message *to* their care team, sent from the "message your care team" box
  on the check-in view (`POST /api/patients/{id}/notes/patient-message`, a
  separate endpoint from the nurse-facing `POST .../notes` so neither caller
  can spoof the other's `source`). Shows up in the same thread as `nurse`
  notes on both the patient and nurse views.
- **`source="ai_concern"`** (always `visible_to_patient=False`): created
  deterministically by `main.py`'s `/ask` endpoint — never by the LLM
  directly — when `ask_question()`'s `concern_flag` comes back true. Forwards
  the patient's question plus the model's stated `concern_reason` to the
  nurse; a one-way patient-to-nurse signal, distinct from the two-way
  `nurse`/`patient` thread above.

**`medications`** — today's medication adherence checklist, separate from
the daily symptom check-in (adherence vs. reporting)
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| patient_id | FK → patients | |
| name | string | e.g. "Cephalexin" |
| dosage | string | e.g. "500 mg" |
| scheduled_time | string | e.g. "8:00 AM" |
| taken | boolean | toggled via `PATCH /api/patients/{id}/medications/{medication_id}` |
| created_at | datetime | |

Never read by `risk.py` — adherence is tracked for the patient's own benefit,
not fed into the escalation decision.

**`qa_messages`** — persisted history for the free-text Q&A chatbot (§5)
| Column | Type | Notes |
|---|---|---|
| id | PK | |
| patient_id | FK → patients | |
| question | text | |
| answer | text | |
| concern_flag | boolean | the model's own read of whether this exchange should notify a nurse (see `notes.source="ai_concern"` above) |
| created_at | datetime | |

`GET /api/patients/{id}/qa-history` returns the full history, oldest first,
for `AskChatBox` to load on mount. `main.py`'s `/ask` endpoint separately
feeds only the **last 5** rows back into the model as prompt context — a
bounded window, not the full table, to avoid unbounded prompt growth.

There is **no separate clinician-note table** — the AI-drafted SOAP-style
note (`draft_clinician_note`, §5) is generated on demand by
`POST /api/patients/{id}/clinician-note` and returned directly to the nurse
to review/edit; nothing is persisted server-side.

**Client-side check-failure telemetry** (not a DB table): failures of the
patient app's ER-recommendation check are recorded **in-memory**, per-worker,
via `backend/app/client_events.py` — deliberately not a DB table, since this
is operational telemetry for a demo-scale deployment rather than clinical
data; a real deployment would ship these to CloudWatch/Sentry instead. See
[Section 7](#7-apis) for the reporting/listing endpoints.

Relationships: a `Patient` has many `Checkin`s (ordered by `created_at`, drives
the photo-timeline view) and many `Note`s; a `Checkin` has at most one `Alert`.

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
| GET | `/api/patients/{id}/followup` | Computed (not stored) follow-up priority + `er_recommended` + reasons, from the deterministic engine in §5 |
| POST | `/api/patients/{id}/followup/report-check-failure` | Patient app reports that its own ER-recommendation check failed after retrying — recorded in-memory (§6) so a nurse knows the check didn't run |
| GET | `/api/followup/check-failures` | Recent check-failure events, for the nurse dashboard indicator |
| POST | `/api/patients/{id}/ask` | Patient asks a free-text recovery question → grounded, guardrailed Q&A layer (§5); a true `concern_flag` deterministically creates an `ai_concern` note; every exchange is persisted to `qa_messages` |
| GET | `/api/patients/{id}/qa-history` | Full Q&A history for a patient, oldest first, for `AskChatBox` to load on mount (§5, §6) |
| POST | `/api/patients/{id}/clinician-note` | Drafts an AI-generated SOAP-style referral note from the patient's latest check-in (§5); not persisted |
| GET | `/api/patients/{id}/notes` | Notes for a patient, newest first; optional `?visible_to_patient=` filter |
| POST | `/api/patients/{id}/notes` | Nurse authors a note to the patient |
| POST | `/api/patients/{id}/notes/patient-message` | Patient authors a message to their care team (`source="patient"`, §6) |
| GET | `/api/patients/{id}/medications` | Today's medication checklist for a patient |
| PATCH | `/api/patients/{id}/medications/{medication_id}` | Toggle a medication's `taken` state |
| GET | `/api/alerts` | List alerts, optional `?status=` filter |
| POST | `/api/alerts/{id}/acknowledge` | Nurse marks an alert as acknowledged (also stamps `acknowledged_at`) |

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

**AWS deployment (deployed and verified during the hackathon; taken down
post-event):** single EC2 instance (`i-0be1514d8e14a3f07`, `t3.medium`,
Ubuntu 22.04) in `us-east-2` (Ohio), account `hackathon-team03`, running the
full Dockerized stack via `docker compose`. Bootstrap script and exact steps
to redeploy are documented in
[README.md § Deployment](../README.md#deployment) and
[`deploy/ec2-user-data.sh`](../deploy/ec2-user-data.sh). Both this instance
and a prior attempt (`i-02b278775131be34e`) were terminated after judging
concluded, to stop cost accrual on the organizer-provided account — the app
is not currently running at any public URL, but can be redeployed in
minutes following the same steps.

- **Verified while live:** all three containers healthy,
  `HackathonEC2BedrockRole` instance role confirmed attached (via instance
  metadata service — the AWS CLI is not installed on the box itself),
  database seeded with 7 sample patients, and real check-ins with photos
  confirmed Bedrock inference working end to end from AWS compute — the
  reasoning layer's rationale/patient-message/nurse-summary came back as
  rich, non-templated AI-authored text rather than the mock provider's fixed
  strings (no local AWS credentials involved). The Incysio rebrand (title,
  header) was confirmed visible on that live deployment, not just locally.

## 10. Challenges

- **AWS IAM access blocked on the org-managed hackathon account — now resolved,
  root-caused to a resource-type distinction in Bedrock's permission model.**
  The `hackathon-team03` AWS account is centrally managed by the event
  organizers, not self-service; `iam:CreateAccessKey` returns an explicit deny
  for team members, so credentials had to be issued rather than self-created.
  Once credentials were issued and usable (`boto3` authenticates fine —
  `sts:GetCallerIdentity` and general SDK calls succeed), a live end-to-end
  test against the deployed backend (`MODEL_PROVIDER=bedrock`) isolated the
  remaining blocker precisely: every `InvokeModel` call failed with

  ```
  AccessDeniedException: User: arn:aws:iam::<AWS_ACCOUNT_ID>:user/hackathon-team03
  is not authorized to perform: bedrock:InvokeModel on resource:
  arn:aws:bedrock:us-east-2:<AWS_ACCOUNT_ID>:inference-profile/us.anthropic.claude-haiku-4-5-20251001-v1:0
  because no identity-based policy allows the bedrock:InvokeModel action
  ```

  This was *not* a credentials problem — it was a missing IAM policy on that
  identity. The app's `try/except` degrade-to-mock design (see
  [Section 5](#5-ai-architecture)) meant the check-in flow kept returning 200s
  with plausible-looking output throughout, with the real error only visible
  inline in `vision_output.observations` / `rationale` — worth calling out on
  the AI Usage Disclosure slide as a case where graceful degradation nearly
  masked a real integration bug.

  **Two IAM fixes were needed.** The first organizer-applied fix denied
  `InvokeModel` entirely (no scoped resource matched at all). The second fix
  scoped the grant to a **foundation-model** resource ARN
  (`arn:aws:bedrock:us-east-2::foundation-model/...`) — but a cross-region
  inference profile is a *distinct resource type* in Bedrock's permission
  model from the foundation model it routes to, with its own ARN
  (`arn:aws:bedrock:us-east-2:<AWS_ACCOUNT_ID>:inference-profile/us.anthropic.claude-haiku-4-5-20251001-v1:0`).
  Granting `InvokeModel` on the foundation-model ARN does not implicitly grant
  it on the inference-profile ARN, and Claude Haiku 4.5 in `us-east-2` can
  only be invoked *through* the `us.`-prefixed cross-region profile, not by
  calling the foundation model directly. A retest after the second fix
  confirmed the same `AccessDeniedException`, now naming the inference-profile
  ARN specifically — precise confirmation of the diagnosis, not a new
  unrelated failure.

  **Resolved: a third grant, scoped to the inference-profile ARN, fixed it.**
  A live end-to-end retest (`MODEL_PROVIDER=bedrock` against the Docker
  Compose backend) confirmed both model layers now succeed against real AWS:
  two separate check-in POSTs, each with a distinct test image and distinct
  symptoms, both returned real model output with no `[bedrock vision
  unavailable: ...]` / `[bedrock reasoning unavailable: ...]` fallback
  markers. The vision layer's `observations` text was specific to each image
  content (e.g. "Image is a solid red color with no visible wound details" vs.
  "Simplified illustration of a surgical incision with mild surrounding
  erythema"), and the rationale/patient message/nurse summary read as
  generated prose grounded in that check-in's specific symptoms, not
  templated text. The overall lesson for the AI Usage Disclosure slide: AWS
  Bedrock's cross-region inference profiles are a genuinely separate IAM
  resource type from the foundation models they route to, and a permission
  grant on one does not cover the other — worth knowing before assuming an
  `AccessDeniedException` means "no access at all" rather than "access to the
  wrong resource type." `MODEL_PROVIDER` remains `mock` by default in the
  committed config; switching the demo/production default to `bedrock` is a
  deliberate team decision, not automatic from this verification passing. See
  the Ollama fallback verification in `backend/tests/test_ollama.py` and the
  README's "Running with real local models (Ollama)" section as the
  standing demo-fallback path regardless.
- **Keeping risk decisions out of the LLM's hands.** Required deliberately
  separating "structured extraction + language generation" (LLM's job) from
  "the actual triage decision" (deterministic rule engine) — see
  [Section 5](#5-ai-architecture). This adds a small amount of orchestration
  complexity (the risk level has to be computed *before* the LLM prompt is
  built, then passed in as a constraint rather than asked for) but was judged
  worth it for a patient-safety use case.
- **EC2 deployment took two attempts.** The first launch attempt surfaced a
  security-group mixup between teams sharing the same AWS account (an easy
  mistake when several teams' resources live in one org-managed account,
  worth double-checking resource IDs against their tags rather than
  assuming). The second attempt, after the Bedrock IAM grant above had
  landed, deployed cleanly and was verified end to end (see §9).
- **Mock vs. real-model quality gap.** The mock provider's templated
  language is deliberately generic so the same code path works with zero
  external dependencies; live Bedrock output was noticeably more specific,
  grounding the rationale/patient-message/nurse-summary in the *exact*
  reported symptoms and vision findings rather than picking from a handful
  of fixed templates — visible directly in the JSON responses captured
  during live verification (§9).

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
- **Scalability considerations — `ask_question()`'s grounding.** The Q&A
  feature grounds answers in a patient's discharge instructions via direct
  context injection — the instructions text is simply included in the
  prompt, no vector database, no embeddings, no retrieval step. At today's
  scale (one short document per patient, a few hundred words) that's the
  right-sized choice: a retrieval pipeline would add real infrastructure and
  failure modes (embedding drift, index staleness, retrieval misses) for
  zero benefit when the entire document already fits in a prompt. The
  scaling path is explicit, though: if a patient's context grew to multiple
  documents, full visit histories, or linked clinical literature, or the
  patient population grew large enough that per-patient context stopped
  fitting comfortably in a single prompt, a proper RAG pipeline (embeddings
  + a vector store + retrieval) would become the right architecture. Because
  `ask_question(patient_context, question)` is already the single seam
  between the app and this logic — the same "swappable provider" interface
  used for `analyze_wound_photo`/`synthesize_risk` — that swap would happen
  entirely inside `models_ai/*.py` and wouldn't require touching the calling
  code in `main.py` or the frontend.

## 12. AI Usage Summary

This section is the submission-ready summary of AI usage on this
project — distinct from the teammate-owned presentation slide's AI Usage
Disclosure, and distinct from [Section 5](#5-ai-architecture)'s technical
architecture writeup. Two separate categories of AI use:

### Runtime AI (what the deployed app itself calls)

Three AI-touched capabilities (check-in vision extraction + reasoning, grounded
Q&A, and an AI-drafted clinician note — see §5), each behind the same
swappable provider interface, plus a fully separate deterministic follow-up/ER
engine that never calls a model at all:

- **Production — deployed and live:** AWS Bedrock, **Anthropic Claude Haiku
  4.5** — a single multimodal model handles both the vision-extraction call
  and the reasoning call, via `boto3`. Confirmed working end to end against
  live AWS (see §10) and **currently running on the deployed EC2 instance**
  with `MODEL_PROVIDER=bedrock`, authenticated by the
  `HackathonEC2BedrockRole` instance role rather than static keys (see §9).
  `MODEL_PROVIDER` remains `mock` in the *committed* config so a fresh clone
  needs no external dependencies.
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
  blocker cost essentially zero implementation time — when the correct
  grant finally landed, the provider worked against live AWS with no code
  changes.
- Graceful degradation nearly masked a real integration bug: the
  degrade-to-mock design kept check-ins returning 200s with plausible output
  while every Bedrock call was failing, with the real error visible only
  inline in `vision_output.observations`. Good resilience, bad
  observability.

---

*Before final submission: deployment URL and access details are in §9 and
verified live. Remaining optional items — screenshots, and post-demo notes on
how the risk-engine tradeoff landed in judge Q&A. Cross-check this doc against
the current README.md / CLAUDE.md for drift before submitting.*
