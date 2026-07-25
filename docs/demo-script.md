# Live demo runbook

Internal runbook, not slides — read once, internalize, don't read aloud
verbatim. Built on the exact scenarios already dry-run tested against the
real API (seed data + one live POST), so every number below is confirmed
correct, not aspirational.

**Setup before judges arrive:** run the app (mock provider is fine and is
the guaranteed-working path — see README), then
`python -m app.seed` for a clean, known-good dataset. Have the nurse
dashboard open in one tab, ready to load the patient list. Do a hard
reload of any open browser tab right after reseeding — `api.js` now throws
on any non-OK response instead of silently rendering an error body as data,
but a stale patient ID from before the reseed will still 404 until the tab
reloads and picks up the new ID.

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

### Scenario A: Priya Patel — the full loop, deterioration then recovery (Key features + AI capabilities + Innovation)

Open her patient detail / timeline view. Four check-ins, oldest to newest:

| Day | Risk | What changed |
|---|---|---|
| 1 | **LOW** (score 24) | mild redness, no discharge |
| 2 | **HIGH** (score 100) | redness now spreading, serous discharge, pain up to 6, fever 37.9 |
| 3 | **HIGH** (score 100) | purulent discharge, fever 38.6 — clearly infected |
| 4 | **back down** | erythema/drainage improving, fever back to 37.2, pain down to 4 |

Between day 3 and day 4, open her **Notes** panel and point out the
nurse note timestamped a few hours after the day-3 alert — she called the
patient, started antibiotics, and asked for a check-in the next day to
confirm.

**Say:** "This is the same patient over four days, and it's the one scenario
that shows the full loop on screen: photo flags a problem, a nurse gets
notified, the nurse actually calls the patient, and the next check-in
confirms it's working. The architecture doesn't just escalate — it closes
the loop." Point at the photo timeline (redness halo growing, then
shrinking) while saying it — this is also where the annotated-diagram
callouts (redness/discharge/dehiscence labels drawn straight from
`vision_output`) are easiest to see change day to day.

**Demonstrates:** Key features (photo timeline, trend detection, nurse
notes), AI capabilities (vision layer reading redness/discharge/spreading
across multiple days), Innovation (the loop is architecturally *and*
visually closed, not just escalation-only).

### Scenario A2: Maria Chen — the healing-well control (don't skip this one)

Open her timeline as-is (don't force-escalate her — that's Scenario B,
below, and needs a *different* currently-low-risk patient if you want both
beats). Three real seeded check-ins, all **LOW**, redness/pain declining
day over day. **Say:** "Not every case escalates — most check-ins are
routine, and this is what a boring, healthy recovery looks like end to end.
That's the point: the system filters for you, it doesn't cry wolf." This is
the only evidence in the demo that the system isn't just alert-happy.

### Scenario A3: Aisha Khan — the model knows when it doesn't know (Innovation — strongest Q&A beat)

Open her single check-in. Vision confidence is deliberately low
(**0.38** — visible now as the confidence meter/percentage next to the
photo, see AI Usage labeling below). Despite mild findings, the low-confidence
guard bumps her to **MEDIUM** specifically so a nurse eyeballs an unreliable
read instead of the patient being auto-reassured on a bad photo.

**Say:** "The vision model doesn't just answer — it tells you when it isn't
sure, and the system is built to defer to a human rather than guess. That's
a deliberate AI-safety behavior, not a side effect." This is arguably the
single best Innovation talking point in the demo and costs nothing to show
— it's already seeded.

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

### AI Usage labeling — point this out explicitly once

On any patient detail view: the risk badge/gauge carries a **"⚙ Rule-engine
decision"** tag, and every LLM-authored field (rationale, patient message,
nurse summary, chat answers) carries a **"✨ AI-generated"** tag. **Say:**
"You don't have to take our word for the architecture split — it's labeled
in the UI." While there, click **"📝 Draft clinician note (AI)"** on the
latest assessment to show the AI-drafted SOAP-style referral note (reuses
the same check-in data, a nurse reviews before it's ever sent anywhere) —
a fourth AI call and a second Medical Documentation touchpoint, both listed
explicitly in the hackathon theme.

The header also carries an **"AI: bedrock ✅"** status pill (polls
`/api/health` every 45s) — if the model provider ever silently degrades
mid-demo, this is the first place it shows, before a judge notices odd
phrasing in a rationale sentence.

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
