import { useEffect, useState } from "react";
import { getCheckins } from "../api";
import RiskBadge from "./RiskBadge";
import WatchlistTags from "./WatchlistTags";
import PainTrendChart from "./PainTrendChart";
import CheckinHistoryTable from "./CheckinHistoryTable";
import NurseNotes from "./NurseNotes";
import Spinner from "./Spinner";
import { recoveryDay } from "../recoveryDay";

function fmtDate(s) {
  return new Date(s).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
}

export default function PatientDetail({ patient, onBack }) {
  const [checkins, setCheckins] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    getCheckins(patient.id).then((c) => {
      setCheckins(c);
      setLoading(false);
    });
  }, [patient.id]);

  const latest = checkins[checkins.length - 1];

  return (
    <div>
      <button className="link" onClick={onBack}>
        ← Back to dashboard
      </button>
      <div className="card">
        <div className="detail-head">
          <div>
            <h2>{patient.name}</h2>
            <p className="muted">
              {patient.procedure}
              {patient.surgery_date && (
                <span className="day-counter"> · Day {recoveryDay(patient.surgery_date)} post-op</span>
              )}
            </p>
          </div>
          {latest && (
            <RiskBadge level={latest.risk_level} score={latest.risk_score} />
          )}
        </div>
        <WatchlistTags procedure={patient.procedure} />

        {loading && <Spinner label="Loading check-in history…" />}
        {!loading && checkins.length === 0 && (
          <div className="empty-state">
            <p className="muted">
              No check-ins yet. This patient hasn't submitted a daily
              check-in — nothing to review until they do.
            </p>
          </div>
        )}

        {latest && (
          <div className={`result result-${latest.risk_level}`}>
            <div className="result-head">
              <span>Latest AI assessment</span>
            </div>
            <p className="nurse-summary">{latest.nurse_summary}</p>
            <p className="muted small">
              <strong>Rationale:</strong> {latest.rationale}
            </p>
          </div>
        )}
      </div>

      {checkins.length > 1 && <PainTrendChart checkins={checkins} />}

      {checkins.length > 0 && (
      <div className="card">
        <h3>Photo timeline · redness trend</h3>
        <div className="timeline">
          {checkins.map((c) => (
            <div key={c.id} className="timeline-item">
              {c.photo_url ? (
                <img className="timeline-photo" src={c.photo_url} alt="incision" />
              ) : (
                <div className="timeline-photo no-photo">no photo</div>
              )}
              <div className="timeline-meta">
                <span className="muted small">{fmtDate(c.created_at)}</span>
                <RiskBadge level={c.risk_level} score={c.risk_score} />
              </div>
              <div className="timeline-tags">
                <span className="tag">redness: {c.vision_output.redness}</span>
                {c.vision_output.discharge !== "none" && (
                  <span className="tag tag-warn">
                    {c.vision_output.discharge}
                  </span>
                )}
                {c.vision_output.wound_edge_separation && (
                  <span className="tag tag-warn">dehiscence</span>
                )}
                {c.symptoms.fever_c && (
                  <span className="tag">{c.symptoms.fever_c}°C</span>
                )}
                <span className="tag">pain {c.symptoms.pain_level}/10</span>
              </div>
            </div>
          ))}
        </div>
      </div>
      )}

      {checkins.length > 0 && <CheckinHistoryTable checkins={checkins} />}

      <NurseNotes patientId={patient.id} />
    </div>
  );
}
