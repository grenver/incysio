# AI Usage & Design Decisions (living doc)

Feeds the **required AI Usage Disclosure slide** and
[docs/TECHNICAL_DOCUMENTATION.md](TECHNICAL_DOCUMENTATION.md). Add to this as
we build — don't reconstruct it at the deadline.

## How AI is used *inside the product* (the two-layer story)

1. **Vision layer** — a vision-capable model reads the wound photo and returns
   **structured findings**: redness severity, whether redness is spreading,
   swelling, discharge type (none/serous/purulent), wound-edge separation, and
   a confidence score.
2. **Reasoning layer** — an LLM writes the clinician rationale and the
   plain-language patient message + nurse summary.
3. **Deterministic risk engine** (not an LLM) — makes the actual low/medium/high
   escalation decision from explicit, documented thresholds.

**Why the split:** in a patient-safety context, a hallucinated risk level is a
clinical hazard. We let the models do extraction and language, and keep the
*decision* transparent, testable, and identical every run. This is a
deliberately stronger safety posture than an "LLM decides everything" design —
and a strong Q&A talking point.

The risk level is computed *before* the LLM prompt is built and passed in as a
constraint, so the model structurally cannot override it — not merely
instructed not to. There's a test for exactly this in
`backend/tests/test_bedrock.py`.

**Genuine multi-layer architecture** — vision call + reasoning call + rule
engine, behind a two-function interface, provider-swappable via one env var.

## Providers

| Provider | Models | Role | Status |
|---|---|---|---|
| `bedrock` | Claude Haiku 4.5 (multimodal — both layers) | **production / deployed** | ✅ live on EC2, verified end to end |
| `ollama` | `qwen2.5vl:7b` vision, `qwen3:8b` reasoning | local dev + live-demo fallback | ✅ implemented, tested |
| `mock` | none — deterministic stub | committed default; every provider's failure-fallback target | ✅ |

`MODEL_PROVIDER=mock` is the committed default so a fresh clone runs with zero
external dependencies. The **deployed EC2 instance runs `bedrock`**, set by
`deploy/ec2-user-data.sh`.

## Deployment

Live at `http://ec2-3-15-219-113.us-east-2.compute.amazonaws.com`
(instance `i-02b278775131be34e`, `us-east-2`). Mock auth — Patient/Nurse toggle,
no credentials. Bedrock is reached via the `HackathonEC2BedrockRole` instance
role, so **no static AWS keys exist anywhere in the repo or on the box**.

No Elastic IP — the team IAM policy lacks `ec2:AllocateAddress`, so the public
DNS name is stable for the instance's lifetime but not across a stop/start.

## How AI (Claude Code) assisted us *building* it

- Scaffolded the full FastAPI + React + SQLAlchemy project.
- Designed the swappable `models_ai` interface so mock → Ollama → Bedrock is a
  contained change.
- Authored the documented risk-threshold engine and the follow-up-priority
  engine, plus their pytest suites (75 tests).
- Implemented the Bedrock and Ollama providers against *mocked* clients, so
  they were complete and tested before live AWS access existed.
- Generated synthetic, clearly-labelled placeholder wound images (no real
  patient data) with a redness tint that trends across days for the demo.
- Diagnosed the Bedrock IAM failure down to the inference-profile-vs-
  foundation-model resource distinction (see below).

_(Capture 2–3 representative prompts/workflows here for the slide.)_

## Key decisions log

| Decision | Rationale |
|---|---|
| Deterministic risk engine, not LLM-decided risk | Patient safety; auditable; testable; reproducible |
| Risk level passed to LLM as a constraint, not requested from it | Model structurally cannot override triage, not just instructed not to |
| Model calls behind 2 functions | Swap local ↔ cloud without touching app/DB/frontend |
| Claude Haiku 4.5 for both layers | One multimodal model covers vision + reasoning; organizer-funded credits cleared the cost question |
| `mock` stays the committed default | Fresh clone runs with zero external deps; EC2 overrides to `bedrock` |
| EC2 + `docker compose` over Elastic Beanstalk | Simplicity within the time box; no `Dockerrun.aws.json` translation layer |
| IAM instance role over static keys | No AWS credentials in repo, `.env`, or on the box |
| psycopg3 (not psycopg2) | Python 3.14 has no psycopg2 wheel; psycopg3 ships one |
| SQLite fallback alongside Postgres | Zero-setup smoke tests / demo resilience |
| Providers degrade to mock on failure | Check-in flow never breaks mid-demo |
| ER banner fails **safe**, not closed, when its check can't run | Rendering nothing on a fetch error is indistinguishable from "you're fine" — the wrong default for the one screen meant to catch a deteriorating patient. One retry with backoff; if that fails, an amber "couldn't verify" message naming the red flags (wound opening, fever ≥ 38 °C, severe or worsening pain). It never claims an ER visit *is* needed — we don't know that — it just refuses to imply the opposite. The failure is reported to the backend, logged, and shown on the nurse dashboard so a human knows the check didn't run |

## Lessons learned (for the disclosure slide)

- **Bedrock cross-region inference profiles are a separate IAM resource type**
  from the foundation models they route to. Three grants were needed: deny-all,
  then a foundation-model ARN (still denied), then the inference-profile ARN
  (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) — which worked. An
  `AccessDeniedException` can mean "access to the wrong resource type," not
  "no access at all."
- **Graceful degradation nearly masked a real bug.** The degrade-to-mock design
  meant check-ins kept returning 200s with plausible output while Bedrock was
  failing; the real error was only visible inline in
  `vision_output.observations`. Good resilience, bad observability — worth
  saying out loud on the slide.
- **Building against mocked clients paid off.** Bedrock and Ollama were fully
  implemented and tested before credentials landed, so the IAM blocker cost
  essentially zero implementation time.
- **Interface-first was the right call.** Adding Bedrock as a third provider
  required no changes to the interface, app logic, DB, or frontend.

## Open questions / to confirm

- [ ] Presentation deck (10–12 slides, incl. the required AI Usage Disclosure
      slide) — **not started**, largest remaining deliverable.
- [ ] Exact submission destination for the technical docs — portal vs. GitHub —
      still to be confirmed with organizers.
- [ ] Whether to demo on `bedrock` (live, better output) or `ollama`/`mock`
      (no network dependency) — decide before the demo slot.
- [ ] Capture representative Claude Code prompts/workflows for the slide.
