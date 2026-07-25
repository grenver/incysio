import { useEffect, useState } from "react";
import { createNote, listNotes } from "../api";

function fmtWhen(s) {
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function NurseNotes({ patientId }) {
  const [notes, setNotes] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  function refresh() {
    listNotes(patientId)
      .then(setNotes)
      .catch(() => setNotes([]));
  }

  useEffect(refresh, [patientId]);

  async function onSubmit(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try {
      await createNote(patientId, text.trim());
      setText("");
      refresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h3>Notes</h3>
      <form onSubmit={onSubmit} className="chat-form">
        <input
          type="text"
          placeholder="e.g. Great progress — keep up the wound care routine."
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" disabled={busy || !text.trim()}>
          {busy ? "Sending…" : "Send"}
        </button>
      </form>

      {notes.length === 0 ? (
        <p className="muted small note-empty">No notes yet.</p>
      ) : (
        <ul className="note-list">
          {notes.map((n) => (
            <li
              key={n.id}
              className={`note-item ${
                n.source === "ai_concern"
                  ? "note-item-concern"
                  : n.source === "patient"
                  ? "note-item-patient"
                  : "note-item-nurse"
              }`}
            >
              {n.source === "ai_concern" && (
                <span className="note-concern-badge">⚠ AI-flagged concern from patient chat</span>
              )}
              {n.source === "patient" && (
                <span className="note-patient-badge">💬 Message from patient</span>
              )}
              <p className="note-text">{n.text}</p>
              <span className="muted small">{fmtWhen(n.created_at)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
