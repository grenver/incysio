# Post-Op Recovery Assistant — Wound Photo Monitoring

**Interon GenAI Hackathon 2026 · Team-03 · Theme: AI for Healthcare Innovation**

Patients recovering from surgery do a **daily check-in**: they upload a photo of
their incision and fill in a short symptom form (pain, temperature, discharge,
spreading redness). The system analyzes both with a two-model AI pipeline,
produces a **risk assessment** (low / medium / high), and either:

- **Low risk** → sends the patient plain-language reassurance and guidance, or
- **Elevated risk** → **escalates to a nurse dashboard** with the photo, symptom
  history, risk score, and a plain-English rationale.

This targets **surgical site infection (SSI) and readmission risk** — a real,
costly clinical problem — with an experience that is demoable and genuinely
useful, not a generic chatbot.

---

## The two-model AI architecture

The intelligence is a genuine **multi-model pipeline**, not one API called twice:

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

Every model call lives behind two functions in
[backend/app/models_ai/](backend/app/models_ai/):

```python
analyze_wound_photo(image_bytes) -> VisionFindings
synthesize_risk(vision, symptoms) -> RiskResult
```

Nothing else in the app (DB, API, frontend) knows which provider answered.
Switch with one env var, `MODEL_PROVIDER`:

| Provider | What it is | Status |
|---|---|---|
| `mock` | deterministic stub, zero external deps | **default — works today** |
| `ollama` | local open-weight models (`qwen2.5vl`, `qwen3`) via HTTP | wired, needs Ollama running |
| _future_ | AWS Bedrock / Claude | drop-in, only these two files change |

We start **local-first and free** to avoid any cloud-billing risk. The Ollama
provider degrades gracefully to the deterministic path if a model call fails, so
the check-in flow never breaks mid-demo.

---

## Tech stack

- **Frontend:** React + Vite — patient check-in view + nurse dashboard
- **Backend:** FastAPI (Python)
- **Database:** Postgres (SQLAlchemy ORM); SQLite fallback for zero-setup runs
- **Storage:** local `uploads/` now; S3 once deployed to AWS
- **Models:** Ollama (`qwen2.5vl:7b` vision, `qwen3:8b` reasoning), mock provider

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

## Running with Postgres (recommended for the real demo)

```bash
docker compose up -d db     # starts Postgres on :5432
cd backend
cp .env.example .env        # DATABASE_URL already points at this Postgres
python -m app.seed
uvicorn app.main:app --port 8000 --reload
```

## Running with real local models (Ollama)

```bash
# install Ollama from https://ollama.com/download, then:
ollama pull qwen2.5vl:7b
ollama pull qwen3:8b

# in backend/.env:  MODEL_PROVIDER=ollama
python -m app.seed          # seeding still uses deterministic findings
uvicorn app.main:app --port 8000 --reload
```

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
      ollama.py          local open-weight provider
frontend/
  src/
    App.jsx            role switch (mock auth) + shell
    api.js             thin API client
    components/        CheckinForm · NurseDashboard · PatientDetail · RiskBadge
docker-compose.yml     Postgres for local dev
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

**Prerequisites**
- An EC2 IAM instance role/profile with `bedrock:InvokeModel` permission (so
  the box can call Bedrock without static AWS keys), once that access exists.
- A security group allowing inbound `80` (frontend) and, optionally, `8000`
  (backend API, for debugging).

**Steps**
1. Launch an EC2 instance (Amazon Linux 2023, `t3.medium` or larger — the
   Postgres + backend + frontend build needs more than `t3.micro` headroom)
   in `us-east-2`, attaching the IAM instance role above.
2. Paste [deploy/ec2-user-data.sh](deploy/ec2-user-data.sh) into the
   instance's **User data** field at launch. It installs Docker + the
   Compose plugin, clones this repo to `/opt/postop`, writes a starter `.env`
   (defaulting to `MODEL_PROVIDER=mock`), and runs `docker compose up -d --build`.
3. Once AWS/Bedrock access is confirmed, SSH in and edit `/opt/postop/.env`
   to set `MODEL_PROVIDER=bedrock` (and `AWS_REGION` / `BEDROCK_MODEL_ID` if
   different from the defaults), then `docker compose up -d --build` again.
4. Visit the instance's public IP/DNS on port 80 for the frontend.

`TODO`: fill in the actual deployed URL, and confirm login/demo instructions,
once this has been run end-to-end against the real AWS account — do not
publish these ahead of an actual deploy.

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
| GET | `/api/patients/{id}/checkins` | full check-in timeline (trend) |
| POST | `/api/patients/{id}/checkins` | submit a check-in (photo + symptoms) |
| GET | `/api/alerts` | escalated alerts |
| POST | `/api/alerts/{id}/acknowledge` | nurse acknowledges an alert |
