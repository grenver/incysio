# Incysio — Post-Op Recovery Assistant with Wound Photo Monitoring

**Interon GenAI Hackathon 2026 · Team-03 · Theme: AI for Healthcare Innovation**

Patients recovering from surgery do a **daily check-in**: they upload a photo of
their incision and fill in a short symptom form (pain, temperature, discharge,
spreading redness). The system analyzes both with a vision → risk-engine →
reasoning pipeline, produces a **risk assessment** (low / medium / high), and
either:

- **Low risk** → sends the patient plain-language reassurance and guidance, or
- **Elevated risk** → **escalates to a nurse dashboard** with the photo, symptom
  history, risk score, and a plain-English rationale.

This targets **surgical site infection (SSI) and readmission risk** — a real,
costly clinical problem — with an experience that is demoable and genuinely
useful, not a generic chatbot.

📄 **[Full technical documentation](docs/TECHNICAL_DOCUMENTATION.md)** —
problem statement, architecture, AI design, database schema, APIs,
deployment guide, challenges, and future enhancements.

---

## The AI architecture: three AI-touched capabilities, one safety philosophy

The intelligence isn't one API called twice — it's three distinct
AI-touched capabilities, all built on the same rule: **an LLM extracts or
writes language; it never makes the safety-critical decision.** That
decision always lives in explicit, testable code.

**1. The check-in pipeline** — vision extraction, then a deterministic risk
engine, then reasoning/language generation:

```
  wound photo ──▶  [ VISION LAYER ]  ──▶  structured findings (JSON)
                   analyze_wound_photo     redness / spreading / swelling /
                                           discharge / dehiscence / confidence
                                                       │
  symptom form ───────────────────────────────────────┤
                                                       ▼
                   [ RISK ENGINE ]  ◀── deterministic, auditable thresholds
                        │                (patient-safety: no hallucinated risk)
                        ▼
                   [ REASONING LAYER ]  ──▶  rationale + patient message +
                   synthesize_risk           nurse summary  (natural language)
```

**2. Grounded Q&A** (`ask_question`) — a patient can ask a free-text question
about their own recovery. The model is grounded via **direct context
injection** (procedure, latest check-in, and the doctor's actual
`discharge_instructions` — no vector DB/retrieval needed at this data size)
and returns a plain-language answer plus a `concern_flag`/`concern_reason`.
Same rule as risk level: the model only *proposes* a concern, the endpoint
code decides — deterministically — whether that turns into a nurse-visible
note.

**3. Deterministic follow-up/ER engine** (`compute_followup_priority`,
[backend/app/followup.py](backend/app/followup.py)) — decides whether a
patient's follow-up gets bumped to high priority or an ER banner shows on the
nurse dashboard. **Not an LLM call at all** — explicit rule-based code
recomputing the same vision/symptom signals `risk.py` already reads. A
patient's *question* (capability 2) and a patient's *clinical findings*
(capability 3) are kept as two structurally separate signals, each
escalating to a human through its own fixed path, never through each other.

A fourth, lower-stakes call, `draft_clinician_note`, reuses check-in data to
draft a SOAP-style referral note for a nurse to review — language generation
only, nothing safety-critical decided, nothing persisted.

Full detail on all four, including the exact follow-up/ER thresholds, is in
[docs/TECHNICAL_DOCUMENTATION.md §5](docs/TECHNICAL_DOCUMENTATION.md#5-ai-architecture).

### Key design decision (see the AI Usage Disclosure slide)

The **escalation decision itself** (low/medium/high) is made by an **explicit,
deterministic rule engine** — *not* freely by the LLM. In a patient-safety
context a hallucinated risk level is a clinical hazard, so:

- the **vision model** does what it's good at — extracting structured findings
  from a photo,
- the **rule engine** ([backend/app/risk.py](backend/app/risk.py)) makes the
  transparent, testable, reproducible escalation decision,
- the **reasoning LLM** does what *it's* good at — writing the clinician
  rationale and warm, jargon-free patient guidance.

This is a stronger clinical-safety story than letting an LLM invent risk levels.

### Swappable model backend

Every model call lives behind four functions in
[backend/app/models_ai/](backend/app/models_ai/):

```python
analyze_wound_photo(image_bytes) -> VisionFindings
synthesize_risk(vision, symptoms) -> RiskResult
ask_question(patient_context, question) -> AskResult
draft_clinician_note(patient_context, checkin) -> ClinicianNoteResult
```

Nothing else in the app (DB, API, frontend) knows which provider answered.
Switch with one env var, `MODEL_PROVIDER`:

| Provider | What it is | Status |
|---|---|---|
| `mock` | deterministic stub, zero external deps | **committed default** — so a fresh clone runs with nothing installed |
| `ollama` | local open-weight models — `qwen2.5vl:7b` (vision) + `qwen3:8b` (reasoning) — via HTTP | wired, tested (incl. graceful-degrade when no server is reachable); local dev / live-demo fallback |
| `bedrock` | AWS Bedrock — **Anthropic Claude Haiku 4.5** via `boto3`, one multimodal model handling both the vision and reasoning calls | ✅ **verified live in production** during the hackathon — ran on a deployed EC2 instance via the `HackathonEC2BedrockRole` instance role (no static keys), confirmed end to end (instance since terminated post-event). Also unit-tested against a mocked client |

We started **local-first and free** (`mock`, then `ollama`) to avoid any
cloud-billing risk while account access was unconfirmed. All three providers
implement the identical fallback contract: if a model call fails or returns
malformed output, they degrade to the deterministic mock text rather than
breaking the check-in flow — the risk *decision* is unaffected either way,
since it never depends on the LLM in the first place (see above).

---

## Tech stack

- **Frontend:** React + Vite — patient check-in view + nurse dashboard
- **Backend:** FastAPI (Python)
- **Database:** Postgres (SQLAlchemy ORM); SQLite fallback for zero-setup runs
- **Storage:** local `uploads/` (Docker volume when containerized); S3 planned once deployed (see Future Enhancements)
- **Models:** AWS Bedrock — Anthropic **Claude Haiku 4.5** via `boto3` (**production — deployed**); Ollama — `qwen2.5vl:7b` (vision) + `qwen3:8b` (reasoning) (local dev / demo fallback); deterministic `mock` provider (default)
- **Containerization:** Docker + Docker Compose (backend, frontend, Postgres); frontend served by **nginx**, reverse-proxying `/api` and `/uploads` to the backend container
- **Testing:** pytest (backend — deterministic risk engine + all three model providers, each with mocked network/SDK calls)
- **Dev tooling:** built with assistance from **Claude Code** (Anthropic's CLI coding agent) — see [docs/TECHNICAL_DOCUMENTATION.md § AI Usage Summary](docs/TECHNICAL_DOCUMENTATION.md#12-ai-usage-summary) for how it was used

---

## Quick start (fastest path — no Docker, no Ollama)

Runs the whole app end-to-end on SQLite with the deterministic mock provider.

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt

# use SQLite + mock so nothing external is required:
#   Windows PowerShell:  $env:DATABASE_URL="sqlite:///./postop.sqlite3"; $env:MODEL_PROVIDER="mock"
#   bash:                export DATABASE_URL="sqlite:///./postop.sqlite3" MODEL_PROVIDER="mock"

python -m app.seed                       # seed 5 synthetic patients
uvicorn app.main:app --port 8000 --reload
```

API is now on http://localhost:8000 (docs at `/docs`).

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Toggle **Patient** / **Nurse** in the top bar.

> Requires Python 3.11+ and Node 18+. Verified on Python 3.14 / Node 26.

---

## Running with Postgres (backend/frontend run locally, DB in Docker)

```bash
docker compose up -d db     # starts just Postgres on :5432
cd backend
cp .env.example .env        # DATABASE_URL already points at this Postgres
python -m app.seed
uvicorn app.main:app --port 8000 --reload
```

## Running the full stack with Docker Compose (all 3 services containerized)

Closest to how the app actually runs once deployed (see
[Deployment](#deployment) below) — Postgres, backend, and frontend (built +
served by nginx) all in containers, wired together automatically.

```bash
docker compose up --build
```

Frontend on http://localhost (port 80), backend API on http://localhost:8000.
`MODEL_PROVIDER` (and `AWS_REGION` / `BEDROCK_MODEL_ID` / `OLLAMA_*`) are read
from a `.env` file at the repo root if present, defaulting to `mock` — see the
comment block at the top of [docker-compose.yml](docker-compose.yml). Seed
data isn't run automatically by `docker compose up`; run it inside the
backend container once it's up:

```bash
docker compose exec backend python -m app.seed
```

> **Note:** this compose setup has been build-tested end to end against a
> real Docker daemon — `docker compose up --build`, seed, and the full
> request path through nginx (`/api/health`, `/api/patients`, `/`, and an
> `/uploads` photo round-trip via a live check-in POST) all verified, plus
> a clean `docker compose down` / `docker compose up -d --build` cycle.

## Running with real local models (Ollama) — local dev / demo fallback

```bash
# install Ollama from https://ollama.com/download, then:
ollama pull qwen2.5vl:7b
ollama pull qwen3:8b

# in backend/.env:  MODEL_PROVIDER=ollama
python -m app.seed          # seeding still uses deterministic findings
uvicorn app.main:app --port 8000 --reload
```

If no Ollama server is reachable, both model calls degrade gracefully to the
deterministic mock text (risk decision is unaffected) rather than erroring —
verified in `backend/tests/test_ollama.py`.

## Running with AWS Bedrock (production provider)

```bash
# in backend/.env:
#   MODEL_PROVIDER=bedrock
#   AWS_REGION=us-east-2
#   BEDROCK_MODEL_ID=us.anthropic.claude-haiku-4-5-20251001-v1:0
# AWS credentials come from the standard boto3 chain (AWS_PROFILE env var,
# ~/.aws/credentials, SSO, or an EC2 instance role) -- never put keys in .env.
python -m app.seed
uvicorn app.main:app --port 8000 --reload
```

**Status: working.** Implemented and unit-tested against a mocked `boto3`
client (`backend/tests/test_bedrock.py`), and verified end to end against live
AWS — this is what the deployed EC2 instance runs. Getting there took three
IAM grants: the third and successful one scoped `bedrock:InvokeModel` to the
cross-region **inference-profile** ARN, which is a distinct IAM resource type
from the foundation-model ARN the earlier fix targeted (see
[docs/TECHNICAL_DOCUMENTATION.md § Challenges](docs/TECHNICAL_DOCUMENTATION.md#10-challenges)
for the exact errors and ARNs).

---

## Risk-escalation thresholds

Full, documented rules live in [backend/app/risk.py](backend/app/risk.py). Summary:

| | Rule |
|---|---|
| **Score bands** | low `0–29` · medium `30–59` · high `60–100` |
| **Force HIGH** | purulent discharge (pus) · wound dehiscence · fever ≥ 38.5 °C |
| **Force MEDIUM** | spreading redness · fever 38.0–38.4 °C · pain ≥ 7/10 · serous discharge + significant redness |
| **Low-confidence guard** | vision confidence < 0.45 on a "low" read → bump to medium for nurse review |

The seeded patients exercise each path: a clean healer, an improver, a clear
**deterioration** (Priya Patel: LOW → HIGH over 3 days), a **sudden spike**
(Robert Feld: dehiscence + fever), and the **low-confidence guard** (Aisha Khan).

---

## Project structure

```
backend/
  app/
    main.py            FastAPI app + endpoints
    config.py          single source of env config
    db.py  models.py   SQLAlchemy engine + ORM (patients, checkins, alerts)
    schemas.py         Pydantic request/response shapes
    risk.py            ⭐ deterministic escalation engine (documented thresholds)
    services.py        check-in pipeline (vision → risk → persist → escalate)
    seed.py            synthetic patients + labelled SVG placeholder photos
    models_ai/         ⭐ the ONLY place a model provider is named
      interface.py       public analyze_wound_photo / synthesize_risk + dispatch
      schemas.py         provider-agnostic VisionFindings / RiskResult contracts
      mock.py            deterministic provider (default)
      ollama.py          local open-weight provider (dev / demo fallback)
      bedrock.py         AWS Bedrock / Claude Haiku 4.5 provider (production)
  tests/               pytest — risk engine + all 3 model providers (mocked network/SDK)
  Dockerfile           backend container image
  requirements.txt     runtime deps · requirements-dev.txt adds pytest
frontend/
  src/
    App.jsx            role switch (mock auth) + shell
    api.js             thin API client
    components/        CheckinForm · NurseDashboard · PatientDetail · RiskBadge
  Dockerfile           Node build stage → nginx static-serve stage
  nginx.conf           serves the built app, proxies /api and /uploads to backend
deploy/
  ec2-user-data.sh     EC2 bootstrap script (Docker + Compose + clone + up)
docs/
  TECHNICAL_DOCUMENTATION.md   required technical documentation deliverable (12 sections)
  architecture-walkthrough.md  internal Q&A prep notes
  demo-script.md                live-demo runbook
docker-compose.yml     full local stack: Postgres + backend + frontend
```

## Deployment

The full stack (Postgres + backend + frontend) is Dockerized and runs
identically locally or on AWS via `docker compose up` — see
[docker-compose.yml](docker-compose.yml). Switching `MODEL_PROVIDER` between
`mock` / `ollama` / `bedrock` is an env var change only, no rebuild of app
logic required.

### Deploy to a fresh EC2 instance

Target: a single EC2 instance in `us-east-2` (Ohio), account
`hackathon-team03`, running the whole stack via Docker Compose. Chosen over
Elastic Beanstalk's multi-container platform for simplicity given the
timebox — it maps directly onto the compose file we already have, with no
extra `Dockerrun.aws.json` translation layer.

**Prerequisites (organizer-provided, already exist — do not recreate)**
- IAM instance role **`HackathonEC2BedrockRole`**, granting
  `bedrock:InvokeModel` on the Claude Haiku 4.5 inference-profile ARN so the
  box can call Bedrock without static AWS keys.
- Security group **`Hackathon-Team03-SG`**, allowing inbound `80` (frontend)
  from the internet and `22` (SSH) restricted to the team's IP.
- EC2 key pair, shared with the team separately (not in this repo).

**Steps**
1. Launch an EC2 instance — **Ubuntu 22.04 LTS**, `t3.small` or `t3.medium`
   (the Postgres + backend + frontend build needs more than `t3.micro`
   headroom) — in `us-east-2`, attaching the `HackathonEC2BedrockRole`
   instance role and the `Hackathon-Team03-SG` security group.
2. Paste [deploy/ec2-user-data.sh](deploy/ec2-user-data.sh) into the
   instance's **User data** field at launch. It installs Docker + the
   Compose plugin, clones this repo to `/opt/postop`, writes a starter `.env`
   (`MODEL_PROVIDER=bedrock`, since this instance has its own IAM role — no
   AWS keys to mount), and runs `docker compose up -d --build`.
3. If a different provider is needed for the demo (e.g. Bedrock access
   issues on the day), SSH in and edit `/opt/postop/.env`, then
   `docker compose up -d --build` again.
4. Visit the instance's public IP/DNS on port 80 for the frontend.

### Deployment history

This was deployed live to AWS during the hackathon and has since been
**taken down post-event** to stop cost accrual on the organizer-provided
account — there is no currently-running public URL, but the steps above
reproduce the same deployment in a few minutes on any AWS account with
Bedrock access.

- **Verified while live:** all three containers (db, backend, frontend)
  healthy, instance role `HackathonEC2BedrockRole` confirmed attached via
  instance metadata, database seeded with 7 sample patients, and real
  check-ins submitted with photos confirmed Bedrock inference working from
  AWS compute — the reasoning layer returned rich, non-templated AI-authored
  rationale/patient-message/nurse-summary text (`model_provider: bedrock` in
  `/api/health`, no local AWS credentials involved).
- Login was mock auth only — toggle **Patient** / **Nurse** in the top bar,
  no credentials needed.
- Instance ID `i-0be1514d8e14a3f07` in `us-east-2` (terminated). A prior
  instance from an earlier deployment attempt (`i-02b278775131be34e`) was
  also terminated, to avoid double-billing.

## Third-party components & AI tools used

**Runtime AI models:**
- AWS Bedrock — **Anthropic Claude Haiku 4.5** (production vision + reasoning provider, verified live on EC2 during the hackathon)
- **Ollama** — locally-hosted `qwen2.5vl:7b` (vision) and `qwen3:8b` (reasoning) open-weight models (dev / demo fallback)

**Major libraries/frameworks:** FastAPI, SQLAlchemy, `psycopg`, `boto3`, `httpx`, `pydantic`/`pydantic-settings`, pytest (backend) · React, Vite (frontend) · PostgreSQL, nginx, Docker/Docker Compose (infra).

**Development tool disclosure:** this codebase was built with substantial assistance from **Claude Code** (Anthropic's CLI coding agent) — used for implementation, the Bedrock/Ollama provider code and their test suites, Docker/deployment scaffolding, and this documentation. This is distinct from the *runtime* AI models listed above (which the deployed app itself calls); see [docs/TECHNICAL_DOCUMENTATION.md § AI Usage Summary](docs/TECHNICAL_DOCUMENTATION.md#12-ai-usage-summary) for more detail, and the team's presentation deck for the full required AI Usage Disclosure.

## Safety & data notes

- **No real patient data or photos.** Seed images are generated SVG
  placeholders, clearly labelled `SYNTHETIC`.
- This is a hackathon prototype and **not a medical device**; it is decision
  *support*, not diagnosis.

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | health + active model provider |
| GET | `/api/patients` | dashboard list, sorted highest-risk first |
| GET | `/api/patients/{id}` | single patient detail |
| GET | `/api/patients/{id}/checkins` | full check-in timeline (trend) |
| POST | `/api/patients/{id}/checkins` | submit a check-in (photo + symptoms) |
| GET | `/api/patients/{id}/followup` | deterministic follow-up priority + ER recommendation |
| POST | `/api/patients/{id}/followup/report-check-failure` | patient app reports its own ER-check failed |
| GET | `/api/followup/check-failures` | recent check-failure events (nurse dashboard indicator) |
| POST | `/api/patients/{id}/ask` | grounded Q&A; a flagged concern creates a nurse-visible note |
| POST | `/api/patients/{id}/clinician-note` | AI-drafted SOAP-style referral note (not persisted) |
| GET | `/api/patients/{id}/notes` | notes for a patient, newest first |
| POST | `/api/patients/{id}/notes` | nurse authors a note to the patient |
| GET | `/api/alerts` | escalated alerts |
| POST | `/api/alerts/{id}/acknowledge` | nurse acknowledges an alert |

Full one-line-per-endpoint reference (including response shapes):
[docs/TECHNICAL_DOCUMENTATION.md §7](docs/TECHNICAL_DOCUMENTATION.md#7-apis).
