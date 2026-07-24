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
    listNotes(patientId).then((notes) => setNote(notes[0] || null));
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
