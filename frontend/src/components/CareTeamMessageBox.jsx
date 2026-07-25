import { useEffect, useState } from "react";
import { listNotes, sendPatientMessage } from "../api";

function fmtWhen(s) {
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

// Patient-side message thread: shows nurse-authored + patient-authored notes
// (never ai_concern -- see models.Note) and lets the patient send a new
// message to their care team, reusing the notes endpoints (extend, don't
// rebuild -- see api.js sendPatientMessage).
export default function CareTeamMessageBox({ patientId }) {
  const [notes, setNotes] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  function refresh() {
    listNotes(patientId, true)
      .then(setNotes)
      .catch(() => setNotes([]));
  }

  useEffect(refresh, [patientId]);

  async function onSubmit(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try {
      await sendPatientMessage(patientId, text.trim());
      setText("");
      refresh();
    } finally {
      setBusy(false);
    }
  }

  const thread = [...notes].sort((a, b) => new Date(a.created_at) - new Date(b.created_at));

  return (
    <div className="card">
      <h3>Message your care team</h3>
      {thread.length > 0 && (
        <ul className="note-list care-team-thread">
          {thread.map((n) => (
            <li
              key={n.id}
              className={`note-item ${n.source === "patient" ? "note-item-patient" : "note-item-nurse"}`}
            >
              <span className="note-author muted small">
                {n.source === "patient" ? "You" : "Care team"}
              </span>
              <p className="note-text">{n.text}</p>
              <span className="muted small">{fmtWhen(n.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={onSubmit} className="chat-form">
        <input
          type="text"
          placeholder="Ask a question or let your care team know how you're doing…"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={busy || !text.trim()}>
          {busy ? "Sending…" : "Send"}
        </button>
      </form>
    </div>
  );
}
