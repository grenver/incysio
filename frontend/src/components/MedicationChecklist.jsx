import { useEffect, useState } from "react";
import { listMedications, setMedicationTaken } from "../api";

// Today's medications adherence checklist -- distinct from the daily
// symptom check-in (adherence vs. reporting, see backend/app/models.py
// Medication docstring). Not part of the risk engine.
export default function MedicationChecklist({ patientId }) {
  const [meds, setMeds] = useState([]);
  const [loading, setLoading] = useState(true);

  function refresh() {
    listMedications(patientId)
      .then((m) => {
        setMeds(m);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }

  useEffect(refresh, [patientId]);

  async function toggle(med) {
    const next = !med.taken;
    setMeds((prev) => prev.map((m) => (m.id === med.id ? { ...m, taken: next } : m)));
    try {
      await setMedicationTaken(patientId, med.id, next);
    } catch {
      setMeds((prev) => prev.map((m) => (m.id === med.id ? { ...m, taken: med.taken } : m)));
    }
  }

  if (loading || meds.length === 0) return null;

  const takenCount = meds.filter((m) => m.taken).length;

  return (
    <div className="card medication-card">
      <h3>
        Today&apos;s medications{" "}
        <span className="muted small">
          ({takenCount}/{meds.length} taken)
        </span>
      </h3>
      <ul className="medication-list">
        {meds.map((m) => (
          <li key={m.id} className={`medication-item ${m.taken ? "medication-item-taken" : ""}`}>
            <label className="checkbox">
              <input type="checkbox" checked={m.taken} onChange={() => toggle(m)} />
              <span className="medication-name">{m.name}</span>
              <span className="muted small medication-detail">
                {m.dosage} · {m.scheduled_time}
              </span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}
