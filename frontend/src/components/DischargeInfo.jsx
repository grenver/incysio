import { useEffect, useState } from "react";
import { getPatient, getFollowup } from "../api";

function fmtAppointment(s) {
  if (!s) return null;
  return new Date(s + "T00:00:00").toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

// Accordion: discharge instructions ("from the doctor") + next appointment,
// plus a plain-language note if follow-up priority has been bumped to HIGH
// (the deterministic reasons from app/followup.py, not an LLM opinion).
export default function DischargeInfo({ patientId }) {
  const [open, setOpen] = useState(false);
  const [patient, setPatient] = useState(null);
  const [followup, setFollowup] = useState(null);

  useEffect(() => {
    getPatient(patientId)
      .then(setPatient)
      .catch(() => setPatient(null));
    getFollowup(patientId)
      .then(setFollowup)
      .catch(() => setFollowup(null));
  }, [patientId]);

  if (!patient) return null;

  const bumped = followup && followup.priority === "high";

  return (
    <div className="card discharge-info">
      <button
        type="button"
        className="link discharge-info-toggle"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        Your discharge instructions & next appointment {open ? "▲" : "▼"}
      </button>

      {open && (
        <div className="discharge-info-body">
          <div>
            <h4>From your doctor</h4>
            <p>{patient.discharge_instructions || "No discharge instructions on file yet."}</p>
          </div>
          <div>
            <h4>Next appointment</h4>
            <p>
              {fmtAppointment(patient.next_appointment) || "Not scheduled yet — contact your care team."}
            </p>
            {bumped && !followup.er_recommended && (
              <p className="discharge-info-bump">
                ⚠ Based on your recent check-ins, your care team may want to
                see you sooner than this date. They've been notified.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
