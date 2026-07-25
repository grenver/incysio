import { useEffect, useState } from "react";
import { listNotes } from "../api";

function fmtWhen(s) {
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function LatestNote({ patientId }) {
  const [note, setNote] = useState(null);

  useEffect(() => {
    // Only nurse-authored, patient-facing notes -- never an ai_concern note
    // forwarded about this same patient's own question.
    listNotes(patientId, true)
      .then((notes) => setNote(notes[0] || null))
      .catch(() => setNote(null));
  }, [patientId]);

  if (!note) return null;

  return (
    <div className="care-team-note">
      <div className="care-team-note-head">✉ Message from your care team</div>
      <p>{note.text}</p>
      <span className="muted small">{fmtWhen(note.created_at)}</span>
    </div>
  );
}
