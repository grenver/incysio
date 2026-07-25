import { useEffect, useState } from "react";
import { listNotes, listPatients } from "../api";

function fmtWhen(s) {
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

// Header notification bell for care-team messages. Patient mode watches the
// current patient's nurse-authored notes; nurse mode watches ai_concern
// notes (patient questions the AI flagged) across every patient. "Unread" is
// just "created after the last time this thread's bell was opened" --
// tracked in localStorage since there's no per-user account system (mock
// auth only, see LoginScreen.jsx).
export default function NotificationBell({ mode, patientId }) {
  const storageKey = mode === "patient" ? `lastViewedNotes:patient:${patientId}` : "lastViewedNotes:nurse";
  const [messages, setMessages] = useState([]);
  const [open, setOpen] = useState(false);
  const [lastViewed, setLastViewed] = useState(() => localStorage.getItem(storageKey) || "1970-01-01T00:00:00Z");

  useEffect(() => {
    let cancelled = false;

    function load() {
      if (mode === "patient") {
        if (!patientId) return;
        listNotes(patientId, true)
          .then((notes) => {
            if (!cancelled) setMessages(notes);
          })
          .catch(() => {});
      } else {
        listPatients()
          .then((patients) =>
            Promise.all(
              patients.map((p) =>
                listNotes(p.id)
                  .then((notes) =>
                    notes
                      .filter((n) => n.source === "ai_concern")
                      .map((n) => ({ ...n, patientName: p.name }))
                  )
                  .catch(() => [])
              )
            )
          )
          .then((perPatient) => {
            if (cancelled) return;
            const all = perPatient.flat().sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
            setMessages(all);
          })
          .catch(() => {});
      }
    }

    load();
    const id = setInterval(load, 30000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [mode, patientId]);

  const unreadCount = messages.filter((m) => new Date(m.created_at) > new Date(lastViewed)).length;

  function toggleOpen() {
    setOpen((v) => !v);
    if (!open) {
      const now = new Date().toISOString();
      localStorage.setItem(storageKey, now);
      setLastViewed(now);
    }
  }

  return (
    <div className="notification-bell-wrap">
      <button
        type="button"
        className="notification-bell"
        onClick={toggleOpen}
        aria-label={`Care team messages${unreadCount > 0 ? ` (${unreadCount} unread)` : ""}`}
        aria-expanded={open}
      >
        ✉
        {unreadCount > 0 && <span className="notification-badge">{unreadCount}</span>}
      </button>
      {open && (
        <div className="notification-dropdown">
          <div className="notification-dropdown-head">Care team messages</div>
          {messages.length === 0 && <p className="muted small">No messages yet.</p>}
          <ul className="notification-list">
            {messages.slice(0, 8).map((m) => (
              <li key={m.id}>
                {mode === "nurse" && <span className="strong">{m.patientName}: </span>}
                <span>{m.text}</span>
                <span className="muted small notification-when">{fmtWhen(m.created_at)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
