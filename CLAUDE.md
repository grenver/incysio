# Project: Post-Op Recovery Assistant with Wound Photo Monitoring

## Event context — Interon GenAI Hackathon 2026

- **Theme:** AI for Healthcare Innovation
- **Team:** Team-03, repo `InteronHackathon2026/Team-03`
- **AWS account:** `hackathon-team03`, region `us-east-2` (Ohio)
- **Schedule:** Thu welcome/planning → Fri 9AM dev begins → Sat 9AM-12PM final dev, 12PM hard submission deadline (no code changes after), 1-3PM live demo + judge Q&A, 3-5PM awards
- **Required deliverables:**
  1. GitHub repo — source code, README, build instructions (must be committed before deadline)
  2. Working application, deployed to AWS if possible (URL + login creds + demo instructions)
  3. Technical documentation — problem statement, solution overview, system architecture, tech stack, AI architecture, database design, APIs, deployment guide, challenges, future enhancements. Confluence is no longer used for this hackathon; docs live at `docs/TECHNICAL_DOCUMENTATION.md` on GitHub (exact submission destination — portal vs. GitHub — still to be confirmed with organizers)
  4. Presentation, 10-12 slides, **must include a required AI Usage Disclosure slide** (tools used, how AI assisted, key prompts/workflows, lessons learned — judges evaluate *how effectively* AI was used, not whether)
  5. Live demo

### Judging criteria (100 pts)
| Category | Weight |
|---|---|
| Innovation & Creativity | 20% |
| AI Utilization | 20% |
| Healthcare Problem & Impact | 15% |
| Technical Architecture | 15% |
| Functionality & Demo | 15% |
| User Experience | 5% |
| Documentation | 5% |
| Presentation & Q&A | 5% |

Innovation + AI Utilization = 40% combined — the biggest levers. Prioritize a genuinely thoughtful AI architecture over feature bloat.

## Product concept

Patients recovering from surgery do a **daily check-in**: upload a photo of their incision + fill a short symptom form (pain level, fever, discharge, redness spreading). The system analyzes both, produces a risk assessment, and either:
- Sends the patient a plain-language guidance message (low risk), or
- Escalates to a **nurse dashboard** with the photo, symptom history, and risk rationale (elevated risk)

This targets surgical site infection / readmission risk — a real clinical problem — and is more technically interesting and demoable than a generic chatbot.

## AI architecture (the "two-layer story")

- **Vision layer:** a vision-capable model reads the wound photo and returns structured findings — redness spread, swelling, discharge presence, wound-edge separation, confidence score.
- **Reasoning/orchestration layer:** an LLM combines those structured findings with the symptom form, produces a risk level (low/medium/high) with rationale, writes the patient-facing message and nurse-facing summary. The low/medium/high decision itself comes from a deterministic rule engine (`backend/app/risk.py`), not the LLM — a hallucinated risk level is a clinical hazard, so escalation stays auditable and testable. The LLM only writes the language.
- Two distinct model calls with two distinct jobs, not one API called twice — worth stating explicitly on the AI Usage Disclosure slide, regardless of which provider answers each call.

### Intended production provider: AWS Bedrock (Claude Haiku 4.5)
**Claude Haiku 4.5, via AWS Bedrock (`boto3`), is the intended production model for both layers** — a single multimodal model handles the vision-extraction call and the reasoning call. The `hackathon-team03` AWS account (`us-east-2`) is organizer-funded with hackathon credits, so Bedrock usage is cleared for cost.

**Current blocker:** credentials are issued and authenticate fine (`sts:GetCallerIdentity` and general SDK calls succeed), but `bedrock:InvokeModel` is still denied. Two IAM fixes so far: the first denied everything, the second scoped the grant to a foundation-model ARN — but Claude Haiku 4.5 in `us-east-2` is only invokable through the cross-region inference-profile ARN (`inference-profile/us.anthropic.claude-haiku-4-5-20251001-v1:0`), a distinct resource type needing its own grant. See `docs/TECHNICAL_DOCUMENTATION.md` § Challenges for the exact error and the policy request sent back to organizers. The Bedrock provider (`backend/app/models_ai/bedrock.py`) is fully implemented and unit-tested against a mocked boto3 client, and has now been verified end-to-end against live AWS up to this IAM boundary.

### Local dev / demo fallback: Ollama
Ollama (`qwen2.5vl:7b` for vision, `qwen3:8b` for reasoning, local HTTP API at `http://localhost:11434`) is the **local development and demo-fallback path** — used for offline dev and as the live-demo backup if Bedrock access doesn't land before the demo. It is not the intended production path.

`MODEL_PROVIDER` still **defaults to `mock`** (deterministic, zero external deps) pending confirmed AWS access — do not flip the default away from `mock` without the user's go-ahead, since only they know when Bedrock credentials are actually usable.

**Design constraint: keep model calls behind a thin interface**, e.g.:
- `analyze_wound_photo(image) -> structured findings`
- `synthesize_risk(vision_output, symptoms) -> risk level, rationale, patient message, nurse summary`

This is what lets `MODEL_PROVIDER` switch between `mock` / `ollama` / `bedrock` without touching app logic, database, or frontend. Do not hardcode a specific model/provider outside these two functions.

## Tech stack

- **Frontend:** React — patient check-in view + nurse dashboard view
- **Backend:** FastAPI (or Node/Express)
- **Database:** Postgres — tables: `patients`, `checkins` (photo_url, symptoms, vision_output JSON, risk_score, ai_summary, timestamp), `alerts`
- **Storage:** S3 for wound photos (once deployed to AWS)
- **Deployment target:** AWS — single EC2 instance running the Dockerized stack via `docker compose` (chosen over Elastic Beanstalk's multi-container platform for simplicity given the time box; see `deploy/ec2-user-data.sh` and README § Deployment)

## MVP scope (given ~1.5 dev days)

Build in this order:
1. Check-in form (photo upload + symptom fields) → local vision model → local reasoning model → risk score, working end to end locally first
2. Seed 3-5 fake patients with placeholder/stock dermatology images — **never use real patient photos**
3. Nurse dashboard: patient list sorted by risk, photo timeline per patient (redness trend over days is a strong, cheap demo visual)
4. Mock auth only — no need for real login system
5. Deploy to AWS once core flow works locally
6. Define and document explicit risk-escalation thresholds (what specific findings tip low→medium→high) — judges will ask about this in Q&A

## Reminders for every session

- Keep commits frequent and pushed to `Team-03` throughout, not batched at the end
- Track open questions / AI usage decisions as they happen — needed for the required disclosure slide and `docs/TECHNICAL_DOCUMENTATION.md` later
- Flag any point where a design choice trades off against a judging category (e.g. simplicity vs. Technical Architecture score) so the team can decide deliberately
