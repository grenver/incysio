import { useEffect, useState } from "react";
import { listPatients, getCheckins, listFollowupCheckFailures } from "../api";
import RiskBadge from "./RiskBadge";
import PatientDetail from "./PatientDetail";
import Spinner from "./Spinner";
import Avatar from "./Avatar";
import RiskLevelsInfo from "./RiskLevelsInfo";

function fmtWhen(s) {
  if (!s) return "—";
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function fmtAppointment(s) {
  if (!s) return "—";
  return new Date(s + "T00:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function PriorityBadge({ priority, erRecommended }) {
  if (priority !== "high") return <span className="muted">—</span>;
  return (
    <span className={`priority-badge ${erRecommended ? "priority-badge-er" : ""}`}>
      {erRecommended ? "ER" : "HIGH"}
    </span>
  );
}

const RISK_LEVELS = ["high", "medium", "low"];

function TrendArrow({ direction }) {
  if (!direction) return null;
  if (direction === "up") return <span className="trend trend-up" title="Risk score increased since the previous check-in">▲</span>;
  if (direction === "down") return <span className="trend trend-down" title="Risk score decreased since the previous check-in">▼</span>;
  return <span className="trend trend-flat" title="Risk score unchanged since the previous check-in">▬</span>;
}

export default function NurseDashboard() {
  const [patients, setPatients] = useState([]);
  const [trends, setTrends] = useState({}); // patientId -> "up" | "down" | "flat"
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [riskFilters, setRiskFilters] = useState(new Set()); // empty = show all
  const [procedureFilter, setProcedureFilter] = useState("");
  // Patients whose app couldn't complete its ER-recommendation check. A quiet
  // screen on the patient side must not be mistaken for a well patient.
  const [checkFailures, setCheckFailures] = useState([]);

  function refresh() {
    setLoading(true);
    listPatients()
      .then((p) => {
        setPatients(p);
        setLoading(false);
        // Trend: compare the last two check-ins' risk_score per patient.
        // Small enough patient count that fetching each one's history
        // client-side is fine -- no new backend endpoint needed.
        Promise.all(
          p.map((patient) =>
            getCheckins(patient.id)
              .then((checkins) => {
                if (checkins.length < 2) return [patient.id, null];
                const prev = checkins[checkins.length - 2].risk_score;
                const latest = checkins[checkins.length - 1].risk_score;
                const direction = latest > prev ? "up" : latest < prev ? "down" : "flat";
                return [patient.id, direction];
              })
              // One patient's history failing shouldn't blank out every trend arrow.
              .catch(() => [patient.id, null])
          )
        ).then((entries) => setTrends(Object.fromEntries(entries)));
      })
      .catch(() => setLoading(false));

    listFollowupCheckFailures()
      .then(setCheckFailures)
      .catch(() => setCheckFailures([]));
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

  // Patients are already returned sorted highest-risk first, so the first
  // one with an open alert is the single most urgent case to surface.
  const topAlert = patients.find((p) => p.open_alerts > 0);

  const procedures = [...new Set(patients.map((p) => p.procedure))].sort();

  function toggleRiskFilter(level) {
    setRiskFilters((prev) => {
      const next = new Set(prev);
      if (next.has(level)) next.delete(level);
      else next.add(level);
      return next;
    });
  }

  const visiblePatients = patients.filter((p) => {
    if (search && !p.name.toLowerCase().includes(search.toLowerCase())) return false;
    if (riskFilters.size > 0 && !riskFilters.has(p.latest_risk_level)) return false;
    if (procedureFilter && p.procedure !== procedureFilter) return false;
    return true;
  });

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
      <RiskLevelsInfo />

      {checkFailures.length > 0 && (
        <div className="check-failure-banner" role="status">
          <span className="check-failure-icon">⚠</span>
          <span>
            <strong>Status check didn&apos;t run</strong> for{" "}
            {checkFailures.map((f) => f.patient_name).join(", ")}. Their app
            couldn&apos;t reach the server, so no escalation check was
            performed — they were shown a generic warn-signs message. Worth a
            manual look.
          </span>
        </div>
      )}

      {topAlert && (
        <div
          className={`alert-banner alert-banner-${topAlert.latest_risk_level}`}
          onClick={() => setSelected(topAlert)}
        >
          <span className="alert-banner-icon">⚠</span>
          <span>
            <strong>{topAlert.name}</strong> —{" "}
            {(topAlert.latest_risk_level || "").toUpperCase()} risk, needs
            review ({topAlert.open_alerts} open alert
            {topAlert.open_alerts > 1 ? "s" : ""})
          </span>
          <span className="link alert-banner-link">View patient →</span>
        </div>
      )}

      {loading && <Spinner label="Loading patients…" />}
      {!loading && patients.length === 0 && (
        <div className="empty-state">
          <p className="muted">No patients yet.</p>
        </div>
      )}

      {!loading && patients.length > 0 && (
        <div className="dash-filters">
          <input
            type="text"
            className="search-input"
            placeholder="Search by name…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="filter-chips">
            {RISK_LEVELS.map((level) => (
              <button
                key={level}
                className={`chip chip-${level} ${riskFilters.has(level) ? "chip-active" : ""}`}
                onClick={() => toggleRiskFilter(level)}
              >
                {level.toUpperCase()}
              </button>
            ))}
          </div>
          <select
            value={procedureFilter}
            onChange={(e) => setProcedureFilter(e.target.value)}
          >
            <option value="">All procedures</option>
            {procedures.map((proc) => (
              <option key={proc} value={proc}>
                {proc}
              </option>
            ))}
          </select>
        </div>
      )}

      {!loading && patients.length > 0 && visiblePatients.length === 0 && (
        <div className="empty-state">
          <p className="muted">No patients match the current filters.</p>
        </div>
      )}

      {!loading && visiblePatients.length > 0 && (
        <table className="patient-table">
          <thead>
            <tr>
              <th>Risk</th>
              <th>Patient</th>
              <th>Procedure</th>
              <th>Last check-in</th>
              <th>Next appt</th>
              <th>Priority</th>
              <th>Alerts</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {visiblePatients.map((p) => (
              <tr
                key={p.id}
                className={`row-${p.latest_risk_level || "none"}`}
                onClick={() => setSelected(p)}
              >
                <td>
                  <RiskBadge level={p.latest_risk_level} score={p.latest_risk_score} />
                  <TrendArrow direction={trends[p.id]} />
                </td>
                <td className="strong patient-name-cell">
                  <Avatar name={p.name} />
                  {p.name}
                </td>
                <td className="muted">{p.procedure}</td>
                <td className="muted small">{fmtWhen(p.latest_checkin_at)}</td>
                <td className="muted small">{fmtAppointment(p.next_appointment)}</td>
                <td>
                  <PriorityBadge priority={p.followup_priority} erRecommended={p.er_recommended} />
                </td>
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
      )}
    </div>
  );
}
