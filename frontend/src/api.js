// Thin API client. All calls are same-origin relative (Vite proxies to :8000).

export async function getHealth() {
  const r = await fetch("/api/health");
  return r.json();
}

export async function listPatients() {
  const r = await fetch("/api/patients");
  return r.json();
}

export async function getPatient(id) {
  const r = await fetch(`/api/patients/${id}`);
  if (!r.ok) throw new Error("patient not found");
  return r.json();
}

export async function getCheckins(patientId) {
  const r = await fetch(`/api/patients/${patientId}/checkins`);
  return r.json();
}

export async function submitCheckin(patientId, symptoms, photoFile) {
  const form = new FormData();
  form.append("symptoms", JSON.stringify(symptoms));
  if (photoFile) form.append("photo", photoFile);
  const r = await fetch(`/api/patients/${patientId}/checkins`, {
    method: "POST",
    body: form,
  });
  if (!r.ok) throw new Error("check-in failed");
  return r.json();
}

export async function askQuestion(patientId, question) {
  const r = await fetch(`/api/patients/${patientId}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  if (!r.ok) throw new Error("ask failed");
  return r.json();
}

export async function listNotes(patientId, visibleToPatient) {
  const q = typeof visibleToPatient === "boolean" ? `?visible_to_patient=${visibleToPatient}` : "";
  const r = await fetch(`/api/patients/${patientId}/notes${q}`);
  return r.json();
}

export async function getFollowup(patientId) {
  const r = await fetch(`/api/patients/${patientId}/followup`);
  return r.json();
}

export async function createNote(patientId, text) {
  const r = await fetch(`/api/patients/${patientId}/notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!r.ok) throw new Error("note failed");
  return r.json();
}

export async function listAlerts(status) {
  const q = status ? `?status=${status}` : "";
  const r = await fetch(`/api/alerts${q}`);
  return r.json();
}

export async function acknowledgeAlert(id) {
  const r = await fetch(`/api/alerts/${id}/acknowledge`, { method: "POST" });
  return r.json();
}
