import { useEffect, useState } from "react";
import { listPatients } from "../api";
import RiskBadge from "./RiskBadge";
import PatientDetail from "./PatientDetail";

function fmtWhen(s) {
  if (!s) return "—";
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function NurseDashboard() {
  const [patients, setPatients] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);

  function refresh() {
    setLoading(true);
    listPatients().then((p) => {
      setPatients(p);
      setLoading(false);
    });
  }

  useEffect(refresh, []);

  if (selected) {
    return (
      <PatientDetail patient={selected} onBack={() => { setSelected(null); refresh(); }} />
    );
  }

  const escalated = patients.filter(
    (p) => p.latest_risk_level === "high" || p.latest_risk_level === "medium"
  ).length;

  return (
    <div>
      <div className="dash-header">
        <h2>Nurse dashboard</h2>
        <div className="dash-stats">
          <span className="stat">
            <strong>{patients.length}</strong> patients
          </span>
          <span className="stat stat-alert">
            <strong>{escalated}</strong> need review
          </span>
          <button className="link" onClick={refresh}>
            ↻ refresh
          </button>
        </div>
      </div>

      {loading && <p className="muted">Loading…</p>}

      <table className="patient-table">
        <thead>
          <tr>
            <th>Risk</th>
            <th>Patient</th>
            <th>Procedure</th>
            <th>Last check-in</th>
            <th>Alerts</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {patients.map((p) => (
            <tr
              key={p.id}
              className={`row-${p.latest_risk_level || "none"}`}
              onClick={() => setSelected(p)}
            >
              <td>
                <RiskBadge level={p.latest_risk_level} score={p.latest_risk_score} />
              </td>
              <td className="strong">{p.name}</td>
              <td className="muted">{p.procedure}</td>
              <td className="muted small">{fmtWhen(p.latest_checkin_at)}</td>
              <td>
                {p.open_alerts > 0 ? (
                  <span className="alert-count">{p.open_alerts}</span>
                ) : (
                  <span className="muted">—</span>
                )}
              </td>
              <td className="muted">→</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
