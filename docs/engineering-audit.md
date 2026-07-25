# Team-03 Audit — Post-Op Recovery Assistant
Interon GenAI Hackathon 2026 · compiled from a full pass of the `Team-03` repo + live screenshots

This is organized against the hackathon guide's own judging categories, since that's what's actually being scored. Each item is tagged **A** (polish), **B** (feature add), or **C** (narrative/documentation) to match the three tracks already agreed on, plus effort so you can sequence it in Claude Code.

---

## Scorecard against the rubric

| Category | Weight | Current read | Top lever |
|---|---|---|---|
| Innovation & Creativity | 20% | Underselling — the safety architecture is genuinely novel but invisible | B: surface the vision→reasoning→rule-engine split visually |
| AI Utilization | 20% | Underselling — 3 real AI calls exist, only 1 is visible in the demo | A+B: label AI output, add a documentation-generation feature |
| Healthcare Problem & Impact | 15% | Strong — closed-loop monitoring, not a one-shot report | C: say this explicitly in the pitch |
| Technical Architecture | 15% | Strong — deterministic decisioning, tested, provider-swappable | Already good; just needs narrating (see C) |
| Functionality & Demo | 15% | Strong — working, deployed, dry-run tested demo script | Already good |
| User Experience | 5% | Weak — real, fixable seams (see A) | A |
| Documentation | 5% | Strong — 1:1 coverage of every required section | One TODO left unfilled (see C) |
| Presentation & Q&A | 5% | Unknown — not reviewed yet, deprioritized per your note | Handle last |

**Read:** you're leaving points on the table in exactly the two categories worth the most (40% combined), not because the work isn't there, but because it isn't visible. Technical Architecture, Functionality, and Impact are already in good shape.

---

## Track A — UI polish

### A1. Wound photo placeholder (Effort: medium)
Your instinct not to use real wound photos is the right call — no rights, and using real ones would raise real ethics/privacy questions. The current SVG (flat tinted oval + tally marks) is fine as a *choice*, the problem is it doesn't look like a deliberate design choice. Two ways to fix that:

- **Option 1 (fastest):** Keep the same illustration but redesign it as an obvious clinical *annotation diagram* rather than a photo-substitute — outline the incision, then overlay labeled callouts pointing at whatever the vision model actually detected that check-in ("redness: severe," "discharge: purulent," an arrow along the spreading edge). This turns the placeholder from "we couldn't get real photos" into "here's the vision model's structured output, visualized" — it becomes evidence of AI Utilization instead of a workaround for its absence. Reuses data you already store (`vision_output`); this is a new SVG-generation function plus a `<VisionAnnotationDiagram>` component, no backend change.
- **Option 2:** A simpler heatmap-style abstraction (severity as a radial gradient with a legend, no attempt at anatomical realism at all) — less work, less impressive, but removes the "almost-photo" uncanny quality entirely.

I'd do Option 1 — it's the one placeholder-image fix that also strengthens your AI Utilization story instead of just looking nicer.

### A2. Native browser controls next to custom UI (Effort: low)
Confirmed in `frontend/src/styles.css` — there's no `input[type="range"]` rule anywhere, and the file input (`CheckinForm.jsx:76`) only has an iOS zoom fix, no visual styling. Everything else (cards, badges, gauge, chart) is custom. This is the single most fixable "disconnected" feeling in the app:
- Style the range slider to match your teal accent (custom `::-webkit-slider-thumb`/`::-moz-range-thumb`, track color, filled portion) — a few dozen lines of CSS, no component logic changes.
- Replace the raw `<input type="file">` with a styled drop-zone/button that shows the same native input underneath (visually hidden) — standard pattern, keeps all existing `onPhoto` logic untouched.

### A3. Camera-first on mobile, file picker on desktop (Effort: very low)
Add `capture="environment"` to the file input (`CheckinForm.jsx:76`). Desktop browsers ignore the attribute and fall back to the normal file picker — you don't need device branching, one attribute covers both cases you described. Worth combining with A2 so the styled drop-zone also shows a live thumbnail preview (you already have `preview` state — just confirm it renders above the fold on mobile widths).

### A4. Mock account switcher / role toggle (Effort: low)
The `role`/`accountType` separation logic is already correct (`App.jsx` — a patient login can't toggle into nurse view). The problem is purely visual: the raw `<select>` "Signed in as (mock)" and the bare Patient/Nurse buttons sit undisguised in the header on every screen, reading as leftover dev tooling. Fix: collapse both into a single small "Demo controls" affordance — a corner icon/pill that expands on click — rather than permanent header real estate. That reframes it as an intentional multi-role demo feature instead of an exposed switch.

### A5. Q&A box (Effort: low)
`AskChatBox.jsx` keeps only one `answer` object in state, so each new question replaces the last — no thread, no scrollback. Change `answer` to an array and append each exchange (`setAnswers(prev => [...prev, {question, text}])`); render the list instead of a single block. You already have a `busy`/"Thinking…" state, which is good — keep it. This is a state-shape change plus a `.map()`, not a redesign.

### A6. Underused login screen (Effort: none — just use it)
`LoginScreen.jsx` already has a real hook: *"Catch infection risk before it becomes a readmission"* with a one-line pitch underneath. It didn't show up in your screenshots because they start post-login. Open the demo on this screen — it's a better cold-open than the dashboard.

---

## Track B — Feature adds that target AI Utilization + Innovation specifically (40% combined)

### B1. Label AI-generated output in the UI (Effort: very low, highest ROI item on this list)
`rationale`, `patient_message`, `nurse_summary`, and every `AskChatBox` answer are genuinely LLM-generated text (via Bedrock/Claude Haiku 4.5), sitting next to a risk badge that's genuinely rule-engine output. Right now both look like plain text — a judge can't tell which is which. Add a small "✨ AI-generated" tag next to the three LLM-authored fields and the chat answers, and (separately) a "Rule-engine decision" tag on the risk badge/gauge itself. This is a few lines of JSX. It's the cheapest, highest-leverage fix on this entire list for the two categories worth the most points — it makes an architecture you already built visible without writing a line of new backend code.

### B2. AI-generated clinician note (Effort: medium)
You already store everything needed (vision findings, symptoms, risk history, rationale). Add one new prompt + endpoint that drafts a short SOAP-style note a nurse could hand to (or send to) the attending doctor — "AI-drafted referral note, nurse to review before sending." This directly hits **Medical Documentation**, one of the domains named explicitly in the hackathon guide's theme list, and it's net-new AI Utilization surface area reusing data you already have, not a new subsystem.

### B3. Surface `vision.confidence` (Effort: very low)
You compute a 0–1 confidence score on every vision call and currently throw it away visually (it only shows up in the low-confidence-guard rationale text). Add it as a small meter/percentage next to the photo. This is free — the data already exists — and it's a concrete "the model tells you when it's unsure" visual, which is a strong AI-forward touch judges notice.

### B4. Voice-to-text symptom entry (Effort: low–medium)
Browser `SpeechRecognition` API into the "Anything else?" free-text field. Cheap to add, adds a modality, and is a nice live-demo beat ("patients don't want to type after surgery").

### B5. Actually demo your two best-hidden scenarios (Effort: none — you already built these)
Your seed data (`backend/app/seed.py`) already contains two scenarios your current demo script doesn't use:
- **Maria Chen** — a clean, healing-well trajectory (redness/pain declining across 3 check-ins). Right now your demo script repurposes her for a *live* force-escalation instead. Show her real seeded arc as-is somewhere — it's the only evidence in your demo that the system doesn't just cry wolf.
- **Aisha Khan** — a deliberately blurry/low-confidence photo (`confidence=0.38`) that the low-confidence guard bumps to MEDIUM specifically so a nurse eyeballs an unreliable read rather than auto-reassuring a patient. This is a genuinely sophisticated AI-safety behavior — "the model knows when it doesn't know, and defers instead of guessing" — sitting completely unused in your current demo script. This is arguably your single best Innovation talking point and it costs zero new engineering to show.

### B6. Close the loop, literally (Effort: low)
You asked whether you need more mock data — you mostly don't (5 patients across 5 different rule-trigger patterns is solid coverage already). The one gap: no scenario currently shows an alert *resulting* in an improved outcome. Add one more day to Priya's timeline, dated after the nurse's "please call us" note, showing risk trending back down (e.g., wound treated, purulent → serous → resolving). That's the one addition that would let you show the full loop on screen: photo → AI flags it → nurse notified → nurse contacts patient → patient improves → next check-in confirms it. Right now the loop is architecturally closed but not visually closed — this one seed addition fixes that.

---

## Track C — Narrative, documentation, and the "is this real engineering" question

You said the AI work feels more like vibecoding than engineering, and asked about "shifting documentation to look more favorable." Two separate things — I'd push back gently on the framing of both.

### On vibecoding
Looking at the actual repo, this isn't vibecoding by any reasonable definition. Vibecoding is generating code you don't understand and haven't verified. What's in this repo:
- A deterministic risk engine with a written rationale for *why* it's deterministic (patient-safety framing), plus a test (`test_synthesize_risk_ignores_llm_supplied_risk_level`) that specifically proves the LLM's own opinion of the risk level is structurally discarded, not just prompted-away.
- A provider abstraction (mock/Ollama/Bedrock) built and tested against mocked clients *before* real AWS access existed, so it was already correct when credentials landed.
- A real bug you found and fixed yourself: `media_type` hardcoded to `image/jpeg` regardless of actual upload format, fixed with magic-byte detection.
- A three-round IAM diagnosis (blanket deny → wrong resource type → correct cross-region inference-profile ARN) that required understanding the actual difference between a foundation-model ARN and an inference-profile ARN — that's not a prompt, that's debugging AWS.
- 75 passing backend tests, a dry-run-tested demo script with real confirmed numbers, and a documented graceful-degradation path (model call fails → deterministic fallback, verified, not assumed).

That's AI-*assisted* engineering — using Claude Code as a fast pair programmer while you made and can defend every architectural call. If a judge asks "why doesn't the LLM set the risk level," you have a one-sentence answer backed by a named test. That's not a low bar to clear; most hackathon teams in three days can't do that. Don't undersell it by hedging in the pitch.

### On "shifting documentation to look more favorable"
I'd drop that framing — not because it's off-limits, but because you don't need it. `docs/TECHNICAL_DOCUMENTATION.md` already maps one-to-one onto every section the hackathon guide asks for (Problem Statement through Future Enhancements), which most teams three days in will not have. The honest version of your story — including the IAM saga documented in Challenges — is a *better* pitch than a polished one, because judges can tell the difference between a real "here's what broke and how we fixed it" account and a sanitized one. Spin risks reading as exactly that if a judge asks a follow-up you can't back up.

One real gap worth fixing, not spinning: `docs/AI_USAGE_AND_DECISIONS.md` has an unfilled placeholder —
> `_(Capture 2–3 representative prompts/workflows here for the slide.)_`

That's a genuine to-do, not a framing problem. Fill it with 2–3 real prompts/workflows from the actual build — the IAM ARN diagnosis, the media-type bug fix, and the provider-abstraction design are all strong, true candidates. This is required content for the disclosure slide and it's currently missing.

---

## Smaller gaps (lower priority, worth knowing about)

| Item | Where | Why it matters | Priority |
|---|---|---|---|
| No auth/authorization beyond the mock role switch — any client can hit any `patient_id` | `main.py`, all endpoints | Expected for an MVP demo; worth one honest line in "Future Enhancements" if not already there, don't over-invest | Low |
| CORS hardcoded to `localhost:5173` only | `main.py` | Confirmed non-issue in prod — `nginx.conf` proxies `/api/` and `/uploads/` same-origin, so the deployed frontend never makes a cross-origin call | Resolved |
| Q&A history is not persisted (wiped on refresh, no DB table) | `AskChatBox.jsx`, `main.py` ask endpoint | Fine for a demo; worth a one-line Future Enhancements mention | Low |
| No automated frontend tests (backend has 75 passing; frontend was smoke-tested manually/Playwright, not CI'd) | `frontend/` | Test-debt, not a demo blocker | Low |
| `list_patients` does 2–3 queries per patient (N+1-ish) | `main.py:list_patients` | Irrelevant at 5–10 patients; would matter at real scale — fine as a documented future-scale note | Very low |

None of these need fixing before the demo. They're the kind of thing that's good to have pre-answered if a judge asks "what would you do with another month," which several of your Future Enhancements already cover.

---

## Track D — Second pass: demo-day risk and a few new gaps

Deeper look at `models.py`, `schemas.py`, `mock.py`, the Dockerfile, and the remaining frontend components. Nothing below overlaps the first pass.

### D1. Dockerfile doesn't use the lock file you already have (Effort: very low, do this one)
The repo has `backend/requirements.lock.txt`, but `backend/Dockerfile` installs from the loose `requirements.txt` (`fastapi>=0.118`, `boto3>=1.35`, etc. — no upper bounds). That means a `docker compose up --build` the morning of the demo could silently pull newer package versions than the ones you've actually tested against, including the night before judging. Two-line fix: `COPY requirements.lock.txt .` + `pip install -r requirements.lock.txt` in the Dockerfile. This is the single highest demo-risk item in this whole audit relative to how cheap the fix is.

### D2. No visible signal of which AI provider is actually live (Effort: low)
`/api/health` already returns `{"status": "ok", "model_provider": ...}`, but nothing in the frontend calls it. If Bedrock silently degrades mid-demo — throttling, a rotated credential, a network blip, anything that's happened at every stage of your IAM saga so far — the *only* visible sign right now is a raw string prepended straight into the nurse-facing rationale sentence in `PatientDetail.jsx`: `"[bedrock reasoning unavailable: {exc}] "`, rendered as plain text with no distinct styling. Live in front of judges, that reads as a bug, not a handled failure — even though the underlying behavior (safe fallback, correct risk decision) is exactly right. Two small fixes:
- A small "AI: Bedrock ✅" status pill somewhere in the header, polling `/api/health` every 30–60s, so *you* notice a silent degrade before a judge does.
- If the fallback text does fire, catch it in the frontend (`rationale.startsWith("[bedrock")`) and render it as a small labeled warning badge instead of letting it run into the sentence.

### D3. No input bounds on the symptom form at the API layer (Effort: very low)
`SymptomForm.pain_level: int = 0` and `fever_c: float | None = None` (`schemas.py`) have no range validation. The slider in the UI constrains pain to 0–10, but the API itself doesn't — a direct POST (curl, Postman, or a technically-curious judge poking at your API, which is a real thing that happens) could send `fever_c: 1000` and it flows straight into `risk.py`. Cheap fix: `Field(ge=0, le=10)` on `pain_level`, a sane bound like `Field(ge=25.0, le=45.0)` on `fever_c`. Small, but it's the kind of thing that separates "student project" from "would ship" in a technical judge's eyes.

### D4. Truncated rationale with no way to read the rest (Effort: very low)
`CheckinHistoryTable.jsx` truncates `rationale` at 90 characters with `…` and no tooltip or expand — in your own screenshots several rows already end mid-sentence ("severe redness with d…"). Add a `title={c.rationale}` attribute for a hover tooltip (one line), or make the cell click-to-expand if you want it more discoverable.

### D5. No timestamp on alert acknowledgment (Effort: low)
`Alert` has `status` (open/acknowledged) but no `acknowledged_at`. Fine for the demo, but if you want the nurse workflow to double as an audit-trail story ("here's proof a human reviewed this within X minutes"), that's a missing field. One column, one migration-equivalent (SQLite/seed just needs the new default).

---

## Track E — Third pass: verification + one real bug worth fixing first

This pass checked for secrets/leaked credentials, dead code, provider parity, test quality, and traced the actual data flow through `api.js` into its consumers. Everything below is new.

### E1. A real, reproducible crash — fix this before anything else on this list (Effort: low)
`api.js` is inconsistent about checking `r.ok`: `getPatient`, `submitCheckin`, `askQuestion`, and `createNote` throw on a bad response; `getHealth`, `listPatients`, `getCheckins`, `getFollowup`, `listAlerts`, `acknowledgeAlert`, and `listNotes` do not — they just return whatever JSON body the server sent, error or not.

Traced one of these all the way through: `NurseNotes.jsx` calls `listNotes(patientId).then(setNotes)`. If `patientId` is stale or invalid, the backend correctly returns a 404 with `{"detail": "Patient not found"}` — but `listNotes` doesn't check for that, so `notes` state becomes that object instead of an array. `notes.length === 0` is `undefined === 0` → `false`, so the code falls into the `notes.map(...)` branch — and `.map()` on a plain object throws a hard `TypeError`. There's no error boundary anywhere in the app (checked — none exists), so React unmounts the whole tree: a blank white screen, not a nice error state.

Here's why this matters specifically for you: the trigger condition is "a patient ID the frontend is holding no longer exists on the backend" — and your own `docs/demo-script.md` tells you to run `python -m app.seed` for a clean dataset right before judges arrive. The seed script deletes and recreates every patient (new IDs). If a browser tab is still open on an old patient's detail view — or even just has stale state cached — from before that reseed, this is exactly the condition that fires. Worth testing deliberately once (open a patient detail view, reseed in another terminal, click around without reloading) so you know what it actually does before finding out live.

Two fixes, do both:
- **Code:** add one shared fetch helper in `api.js` that throws on any non-OK response, and use it everywhere instead of the current mix of patterns. Small, mechanical change — turns every one of these into the same safe behavior as `getPatient`/`submitCheckin` already have.
- **Operational, zero code:** always do a full hard reload of the browser tab immediately after re-running the seed script, before judges arrive. Doesn't fix the underlying bug but removes the specific trigger from your actual demo-day routine.

### E2. Clean bill of health on a few things worth actually checking, not just assuming
- **No secrets in the repo.** Checked `.gitignore` (properly excludes `.env`, `uploads/`, `*.sqlite3`) and grepped tracked files for AWS access-key patterns and private-key headers — nothing found. Worth having actually verified this rather than assumed it, given the repo is public and you've handled real AWS credentials this week.
- **No debug leftovers.** Grepped for `TODO`, `FIXME`, `console.log`, `debugger` across every `.py`/`.jsx`/`.js` file — none. Clean.
- **Ollama has full parity with Bedrock** — same prompts, same graceful-degrade-to-mock pattern, same "risk decision stays deterministic" design. If Bedrock access ever flakes and you fall back to Ollama live, behavior won't surprise you.
- **The pytest suite is genuinely strong, not just numerous.** `test_risk.py` and `test_followup.py` specifically test threshold boundaries ("just below the threshold does NOT force escalation" style tests, not just "above threshold does"), plus explicit determinism tests and regression tests pinned to each seeded patient scenario. This is the kind of test suite that would hold up to a judge asking to see it, not just a count to cite.

---

## Suggested order of operations

1. **E1** (fix `api.js` error handling) — 20 minutes, this is a real crash bug triggered by a step your own demo script tells you to do. Fix this before anything else, including D1.
2. **D1** (Dockerfile → lock file) — 2 minutes, pure demo-risk reduction.
3. **B1** (label AI output) — 15 minutes, unlocks the biggest perception fix on the list.
4. **D3 + D4** (input bounds, rationale tooltip) — 15 minutes combined, cheap correctness/polish wins.
5. **A2 + A3** (style slider/file input, add camera capture) — half a day, fixes the most visible "disconnected" seam.
6. **A4 + A5** (demo controls, chat threading) — half a day.
7. **B5 + B6** (surface Maria/Aisha, extend Priya's arc one day) — an hour, all seed-data-only changes, no new UI.
8. **D2** (provider status pill + styled degrade badge) — an hour, do after B5/B6 since it's most useful once you're actively demoing multiple scenarios.
9. **A1** (redesign the wound illustration as an annotated diagram) — the biggest single Track A item, do it once the smaller wins above are banked.
10. **B2 + B3** (clinician note, confidence meter) — as time allows, in that order.
11. **D5** (alert acknowledged_at) — only if you want the audit-trail angle for Q&A; skip otherwise.
12. **C** — fill the AI_USAGE_AND_DECISIONS.md prompt-log gap, then update the demo script to include the Maria/Aisha/extended-Priya beats. Do this last, since it depends on B5/B6 landing first.
13. Presentation deck — last, once the app itself reflects the above (you already flagged this as not urgent).
