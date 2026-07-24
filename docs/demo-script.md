# Live demo runbook

Internal runbook, not slides — read once, internalize, don't read aloud
verbatim. Built on the exact scenarios already dry-run tested against the
real API (seed data + one live POST), so every number below is confirmed
correct, not aspirational.

**Setup before judges arrive:** run the app (mock provider is fine and is
the guaranteed-working path — see README), then
`python -m app.seed` for a clean, known-good dataset. Have the nurse
dashboard open in one tab, ready to load the patient list.

---

## 1. Problem (30 sec)

Patients go home after surgery with no monitoring until their next
follow-up. Early infection signs — spreading redness, discharge, fever,
wound separation — get missed until they're bad enough to cause a
readmission. Nurses have no way to see, at a glance, which of their
post-op patients need attention *today*.

## 2. Solution (30 sec)

A daily check-in: photo of the incision + a short symptom form. The system
reads the photo, combines it with the symptoms, computes a risk level, and
either reassures the patient directly or puts them in front of a nurse —
automatically.

## 3. Walkthrough — map each seeded scenario to what it proves

### Scenario A: Priya Patel — the deterioration arc (Key features + AI capabilities)

Open her patient detail / timeline view. Three check-ins, oldest to newest:

| Day | Risk | What changed |
|---|---|---|
| 1 | **LOW** (score 24) | mild redness, no discharge |
| 2 | **HIGH** (score 100) | redness now spreading, serous discharge, pain up to 6, fever 37.9 |
| 3 | **HIGH** (score 100) | purulent discharge, fever 38.6 — clearly infected |

**Say:** "This is the same patient over three days. The system caught the
turn on day 2 — spreading redness plus discharge is enough to escalate on
its own — before day 3's purulent discharge made it obvious to anyone
looking." This is the strongest visual in the whole demo: point at the
photo timeline (redness halo visibly growing) while saying it.

**Demonstrates:** Key features (photo timeline, trend detection), AI
capabilities (vision layer reading redness/discharge/spreading from the
photo across multiple days).

### Scenario B: live check-in, force-escalation with no photo (AI capabilities + Business value)

Do this one live, not from seed data — it's more convincing when a judge
watches it happen. Submit a check-in for a currently-low-risk patient (e.g.
Maria Chen) with **no photo**, pain level 8, fever 38.9.

**What happens and why it matters:**
- No photo submitted → vision layer returns a safe "no image" default
  (confidence 0.0, no findings) instead of erroring. **Say:** "A missing
  photo doesn't break the flow — it just means the decision leans more on
  the symptom form." (Confirmed: this returns cleanly, not a 500 — see
  `backend/tests/test_bedrock.py` / `test_ollama.py` "no image" cases and
  the dry-run notes from this week.)
- Fever ≥ 38.5°C **forces** the risk to HIGH regardless of anything else
  — this is a hard-coded rule (`backend/app/risk.py`), not something the
  LLM decided. Score in the dry run: 68/100, level HIGH.
- The check-in immediately produces an **open alert** on the nurse
  dashboard. Switch to the Nurse view, show the new alert at the top
  (sorted highest-risk-first), then click **Acknowledge** to show the
  nurse-side workflow closing the loop.

**Demonstrates:** AI capabilities (graceful degradation, not just the happy
path), Technical Architecture (deterministic force-rules a judge can be
told the exact threshold for), Business value (a nurse sees this in
seconds instead of a patient calling in three days later with a real
infection).

### If asked "what if the AI is wrong / hallucinates a risk level"

Say directly: it can't — the risk level is computed by
`backend/app/risk.py` *before* the LLM prompt is even built, and the LLM's
JSON response is parsed such that a `risk_level` key in its output is never
read. There's a test that proves this
(`test_synthesize_risk_ignores_llm_supplied_risk_level`). This is usually
the single best answer to give in Q&A — see
`docs/architecture-walkthrough.md` for the full version if you need to go
deeper.

## 4. Business value (15 sec close)

Catches infection risk days earlier than "wait for the follow-up
appointment," with a triage step that filters out the (majority) low-risk
check-ins automatically so nurses only see what actually needs a human —
this is the same effective idea as ER triage, applied to post-op recovery.

---

## If something breaks live

- Model call fails (Bedrock/Ollama down/unreachable): the app **doesn't
  error** — it silently degrades to deterministic mock text, and the risk
  decision is unaffected. If a judge notices oddly generic phrasing in the
  rationale, that's what's happening; you can say so openly, it's the
  designed-for behavior, not a bug.
- If Bedrock access still hasn't landed by demo time: run on `ollama` (if a
  local server + models are set up beforehand) or `mock` — the risk logic
  and dashboard behavior are identical either way, only the natural-language
  text generation differs.
