# Architecture walkthrough (internal — for your own Q&A prep)

Not a deliverable. Short notes on the two things most likely to come up in
judge Q&A, pointing at actual code rather than restating the README.

## Why the LLM can never set the risk level

The whole "risk decision stays out of the LLM's hands" claim isn't just
docs — it's structural, in two places:

1. **`backend/app/risk.py::score_risk()`** takes `VisionFindings` + the raw
   symptom dict and returns `(level, score, flags)` using fixed point values
   and hard-coded thresholds (`_SEVERITY_POINTS`, `_DISCHARGE_POINTS`, the
   `force_high`/`force_medium` booleans). No model call happens in this
   function. Same inputs always produce the same output — see
   `test_score_risk_is_deterministic` in `backend/tests/test_risk.py`.

2. **`backend/app/models_ai/bedrock.py::synthesize_risk()`** calls
   `score_risk()` *first* (line ~92: `level, score, flags = score_risk(vision, symptoms)`),
   then builds the LLM prompt with that level already baked in as a
   constraint ("Do NOT change the risk level — it is already decided"), and
   when it parses the LLM's JSON response back
   (`RiskResult(risk_level=level, risk_score=score, rationale=data.get("rationale", ""), ...)`)
   it only reads `rationale`/`patient_message`/`nurse_summary` off the
   response — `risk_level` and `risk_score` come from the local variables,
   never from `data`. Even if the LLM's JSON included a `"risk_level": "low"`
   key, it would be silently ignored — there's no code path that reads it.

   `backend/tests/test_bedrock.py::test_synthesize_risk_ignores_llm_supplied_risk_level`
   proves this directly: it feeds the mock client a response with
   `"risk_level": "high"` on a case that scores "low", and asserts the result
   is still "low".

If asked "what stops the AI from just deciding," the answer is: it's never
given the chance — the decision is computed in plain Python before the LLM
prompt is even built, and the response parser structurally can't read a risk
level back out.

## What happens end to end on a real deploy

In order, if you were building the demo box today (see
`deploy/ec2-user-data.sh` and `docker-compose.yml`):

1. **EC2 instance boots** with an IAM role attached (needs only
   `bedrock:InvokeModel` for the current code — see the comment block at the
   top of `ec2-user-data.sh`).
2. **User-data script runs as root at first boot**: installs Docker + the
   Compose CLI plugin (AL2023 doesn't ship Compose v2 with the base `docker`
   package, hence the manual plugin download), clones the repo to
   `/opt/postop`, and writes a starter `.env` there with
   `MODEL_PROVIDER=mock` (safe default — nothing to break before AWS access
   is confirmed) plus `AWS_REGION`/`BEDROCK_MODEL_ID`.
3. **`docker compose up -d --build`** builds and starts three containers,
   defined in `docker-compose.yml`:
   - `db` — Postgres, with a healthcheck the other services wait on.
   - `backend` — built from `backend/Dockerfile` (`python:3.12-slim`, installs
     `requirements.txt`, runs `uvicorn app.main:app` on `:8000`). Gets
     `MODEL_PROVIDER`/`AWS_REGION`/`BEDROCK_MODEL_ID`/`OLLAMA_*` from the
     `.env` file via Compose variable substitution — no AWS keys are ever
     baked into the image; on EC2 they come from the instance role via
     boto3's default credential chain automatically.
   - `frontend` — two-stage build (`frontend/Dockerfile`): Node stage runs
     `npm install && npm run build`, then an nginx stage serves the static
     `dist/` output on port 80 and reverse-proxies `/api/*` and `/uploads/*`
     to the `backend` container (`frontend/nginx.conf`) — this is what lets
     the React app keep using relative fetch URLs (`/api/patients`, etc.) in
     every environment, dev or prod, without a CORS dance.
4. **Switching to Bedrock once credentials land** is a one-line edit —
   `MODEL_PROVIDER=bedrock` in `/opt/postop/.env` — followed by
   `docker compose up -d --build`. No code changes, because both
   `bedrock.py` and `ollama.py` implement the exact same two-function
   interface (`analyze_wound_photo`, `synthesize_risk`) that
   `models_ai/interface.py` dispatches on.

Update: the Docker build has since been run and verified locally
(`docker compose up --build`, all three services healthy). Seeded the
containerized Postgres (`docker compose exec backend python -m app.seed`),
confirmed `/api/health`, `/api/patients`, `/`, and a full check-in POST
(including the resulting photo) all round-trip correctly through nginx on
port 80 — not just direct backend access on 8000 — and that
`docker compose down` followed by `docker compose up -d --build` comes back
up cleanly. The remaining gap is the EC2 script itself: `deploy/ec2-user-data.sh`
has **not** been run against a real EC2 box. If asked "have you deployed
this," the honest answer is "Docker Compose stack verified locally end to
end, not yet run on AWS."

Update 2: Bedrock itself is now confirmed working end to end against live
AWS — the earlier `AccessDeniedException` on `InvokeModel` (see
`docs/TECHNICAL_DOCUMENTATION.md` § Challenges) is resolved after two organizer IAM
fixes, the second correctly scoping the grant to the cross-region
inference-profile ARN rather than the foundation-model ARN. Verified with
`MODEL_PROVIDER=bedrock` against the Docker Compose backend: two separate
check-in POSTs, each with a distinct test image and distinct symptoms, both
returned real model output on both layers (no `[bedrock vision unavailable:
...]` / `[bedrock reasoning unavailable: ...]` fallback markers) — the
vision layer's `observations` text was specific to each image (e.g. "Image
is a solid red color with no visible wound details" vs. "Simplified
illustration of a surgical incision with mild surrounding erythema"), and
the rationale/patient message/nurse summary read as generated prose, not
template text. `MODEL_PROVIDER` remains `mock` by default in the committed
config — switching the demo/production default to `bedrock` is a deliberate
decision, not something this verification changes on its own.
