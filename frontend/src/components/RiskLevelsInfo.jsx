import { useState } from "react";

const EXPLANATIONS = [
  { level: "low", text: "Healing as expected — no action needed beyond your next daily check-in." },
  { level: "medium", text: "A couple of things are worth watching — a nurse will review your photo." },
  { level: "high", text: "Signs that need prompt attention — your care team is notified right away." },
];

export default function RiskLevelsInfo() {
  const [open, setOpen] = useState(false);

  return (
    <div className="risk-info">
      <button
        type="button"
        className="link risk-info-toggle"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        What do risk levels mean? {open ? "▲" : "▼"}
      </button>
      {open && (
        <ul className="risk-info-list">
          {EXPLANATIONS.map((e) => (
            <li key={e.level}>
              <span className={`risk-badge risk-${e.level}`}>{e.level.toUpperCase()}</span>
              <span>{e.text}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
