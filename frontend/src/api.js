// Thin API client. All calls are same-origin relative (Vite proxies to :8000).

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// Every call goes through here so a non-OK response always throws instead of
// silently returning the error body as if it were data. Without this, a 404
// like {"detail": "Patient not found"} flows into component state where an
// array is expected -- notes.length is undefined, the code falls into
// notes.map(), and .map() on a plain object throws a TypeError that unmounts
// the whole React tree (no error boundary exists). The realistic trigger is a
// re-seed: `python -m app.seed` recreates every patient with new IDs, so any
// tab still holding an old patient ID starts 404ing on its next fetch.
async function request(path, options) {
  const r = await fetch(path, options);
  if (!r.ok) {
    let detail = "";
    try {
      const body = await r.json();
      detail = body?.detail ?? "";
    } catch {
      // Non-JSON error body (nginx 502, gateway timeout) -- fall back to status.
    }
    throw new ApiError(detail || `${r.status} ${r.statusText}`, r.status);
  }
  return r.json();
}

export function getHealth() {
  return request("/api/health");
}

export function listPatients() {
  return request("/api/patients");
}

export function getPatient(id) {
  return request(`/api/patients/${id}`);
}

export function getCheckins(patientId) {
  return request(`/api/patients/${patientId}/checkins`);
}

export function submitCheckin(patientId, symptoms, photoFile) {
  const form = new FormData();
  form.append("symptoms", JSON.stringify(symptoms));
  if (photoFile) form.append("photo", photoFile);
  return request(`/api/patients/${patientId}/checkins`, {
    method: "POST",
    body: form,
  });
}

export function askQuestion(patientId, question) {
  return request(`/api/patients/${patientId}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

export function getQaHistory(patientId) {
  return request(`/api/patients/${patientId}/qa-history`);
}

export function listNotes(patientId, visibleToPatient) {
  const q = typeof visibleToPatient === "boolean" ? `?visible_to_patient=${visibleToPatient}` : "";
  return request(`/api/patients/${patientId}/notes${q}`);
}

export function getFollowup(patientId) {
  return request(`/api/patients/${patientId}/followup`);
}

// Tells the backend the patient app couldn't complete the ER-recommendation
// check, so a nurse can see it didn't run. Observational only -- never feeds
// the deterministic follow-up/risk engines.
export function reportFollowupCheckFailure(patientId) {
  return request(`/api/patients/${patientId}/followup/report-check-failure`, {
    method: "POST",
  });
}

export function listFollowupCheckFailures() {
  return request("/api/followup/check-failures");
}

export function createNote(patientId, text) {
  return request(`/api/patients/${patientId}/notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
}

export function sendPatientMessage(patientId, text) {
  return request(`/api/patients/${patientId}/notes/patient-message`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
}

export function listMedications(patientId) {
  return request(`/api/patients/${patientId}/medications`);
}

export function setMedicationTaken(patientId, medicationId, taken) {
  return request(`/api/patients/${patientId}/medications/${medicationId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ taken }),
  });
}

export function listAlerts(status) {
  const q = status ? `?status=${status}` : "";
  return request(`/api/alerts${q}`);
}

export function acknowledgeAlert(id) {
  return request(`/api/alerts/${id}/acknowledge`, { method: "POST" });
}

// AI-drafted SOAP-style note for a nurse to review before handing to the
// attending doctor -- reuses the patient's latest check-in, no new subsystem.
export function getClinicianNote(patientId) {
  return request(`/api/patients/${patientId}/clinician-note`, { method: "POST" });
}
