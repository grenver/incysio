import RiskBadge from "./RiskBadge";
import { SYMPTOM_ICONS } from "../symptomIcons";

function fmtDateTime(s) {
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function snippet(text, max = 90) {
  if (!text) return "—";
  return text.length > max ? text.slice(0, max).trimEnd() + "…" : text;
}

export default function CheckinHistoryTable({ checkins }) {
  // Newest first for a scan-down history view (photo timeline above stays
  // oldest-first, since it's a left-to-right trend visual).
  const rows = [...checkins].reverse();

  return (
    <div className="card">
      <h3>Full check-in history</h3>
      <div className="history-scroll">
        <table className="history-table">
          <thead>
            <tr>
              <th>Date</th>
              <th>Risk</th>
              <th>Pain</th>
              <th>Temp</th>
              <th>Rationale</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id}>
                <td className="muted small">{fmtDateTime(c.created_at)}</td>
                <td>
                  <RiskBadge level={c.risk_level} score={c.risk_score} />
                </td>
                <td>{SYMPTOM_ICONS.pain} {c.symptoms?.pain_level ?? "—"}/10</td>
                <td>{c.symptoms?.fever_c ? `${SYMPTOM_ICONS.fever} ${c.symptoms.fever_c}°C` : "—"}</td>
                <td className="muted small rationale-cell" title={c.rationale}>
                  {snippet(c.rationale)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
