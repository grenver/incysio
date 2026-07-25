import { useEffect, useState } from "react";
import { getCheckins, listAlerts, acknowledgeAlert, getFollowup, getClinicianNote } from "../api";
import { splitDegradeNotice } from "../aiDegrade";
import RiskBadge from "./RiskBadge";
import RiskGauge from "./RiskGauge";
import RiskLevelsInfo from "./RiskLevelsInfo";
import WatchlistTags from "./WatchlistTags";
import PainTrendChart from "./PainTrendChart";
import CheckinHistoryTable from "./CheckinHistoryTable";
import NurseNotes from "./NurseNotes";
import Spinner from "./Spinner";
import { recoveryDay } from "../recoveryDay";
import { SYMPTOM_ICONS } from "../symptomIcons";

function fmtDate(s) {
  return new Date(s).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
}

function fmtAppointment(s) {
  if (!s) return null;
  return new Date(s + "T00:00:00").toLocaleDateString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

export default function PatientDetail({ patient, onBack }) {
  const [checkins, setCheckins] = useState([]);
  const [loading, setLoading] = useState(true);
  const [openAlert, setOpenAlert] = useState(null);
  const [acking, setAcking] = useState(false);
  const [followup, setFollowup] = useState(null);
  const [clinicianNote, setClinicianNote] = useState(null);
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteError, setNoteError] = useState(null);

  function refreshAlerts(latestCheckinId) {
    listAlerts("open")
      .then((alerts) => {
        const mine = alerts.find(
          (a) => a.patient_id === patient.id && a.checkin_id === latestCheckinId
        );
        setOpenAlert(mine || null);
      })
      .catch(() => setOpenAlert(null));
  }

  useEffect(() => {
    setLoading(true);
    getCheckins(patient.id)
      .then((c) => {
        setCheckins(c);
        setLoading(false);
        const latestCheckin = c[c.length - 1];
        if (latestCheckin) refreshAlerts(latestCheckin.id);
      })
      .catch(() => {
        setCheckins([]);
        setLoading(false);
      });
    getFollowup(patient.id)
      .then(setFollowup)
      .catch(() => setFollowup(null));
  }, [patient.id]);

  async function onAcknowledge() {
    if (!openAlert) return;
    setAcking(true);
    try {
      await acknowledgeAlert(openAlert.id);
      setOpenAlert(null);
    } finally {
      setAcking(false);
    }
  }

  async function onDraftNote() {
    setNoteBusy(true);
    setNoteError(null);
    try {
      const res = await getClinicianNote(patient.id);
      setClinicianNote(res.note);
    } catch (err) {
      setNoteError(err.message || "Could not draft a note");
    } finally {
      setNoteBusy(false);
    }
  }

  const latest = checkins[checkins.length - 1];
  const dayOne = checkins[0];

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
            {patient.next_appointment && (
              <p className="muted small">
                Next appointment: <strong>{fmtAppointment(patient.next_appointment)}</strong>
              </p>
            )}
          </div>
          {latest && (
            <div className="risk-gauge-wrap">
              <RiskGauge level={latest.risk_level} score={latest.risk_score} />
              <span className="rule-engine-tag" title="The low/medium/high decision is made by a deterministic rule engine, not the LLM.">
                ⚙ Rule-engine decision
              </span>
            </div>
          )}
        </div>

        {followup && followup.priority === "high" && (
          <div className={`priority-banner ${followup.er_recommended ? "priority-banner-er" : ""}`}>
            <strong>{followup.er_recommended ? "⚠ ER recommended" : "⚠ Follow-up priority: HIGH"}</strong>
            <ul>
              {followup.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        )}

        <WatchlistTags procedure={patient.procedure} />
        <RiskLevelsInfo />

        {openAlert && (
          <button className="ack-button" onClick={onAcknowledge} disabled={acking}>
            {acking ? "Marking reviewed…" : "✓ Mark as reviewed"}
          </button>
        )}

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
              <span className="ai-generated-tag">✨ AI-generated</span>
            </div>
            <p className="nurse-summary">{latest.nurse_summary}</p>
            {(() => {
              const { notice, rest } = splitDegradeNotice(latest.rationale);
              return (
                <>
                  {notice && <span className="degrade-badge">⚠ {notice}</span>}
                  <p className="muted small">
                    <strong>Rationale:</strong> {rest}
                  </p>
                </>
              );
            })()}
            {typeof latest.vision_output?.confidence === "number" && (
              <div className="confidence-meter" title="Vision model's confidence in its own read of this photo">
                <span className="muted small">Vision confidence</span>
                <div className="confidence-track">
                  <div
                    className="confidence-fill"
                    style={{ width: `${Math.round(latest.vision_output.confidence * 100)}%` }}
                  />
                </div>
                <span className="muted small">{Math.round(latest.vision_output.confidence * 100)}%</span>
              </div>
            )}
            <div className="clinician-note-block">
              <button type="button" className="secondary" onClick={onDraftNote} disabled={noteBusy}>
                {noteBusy ? "Drafting…" : "📝 Draft clinician note (AI)"}
              </button>
              {noteError && <p className="error small">{noteError}</p>}
              {clinicianNote && (() => {
                const { notice, rest } = splitDegradeNotice(clinicianNote);
                return (
                  <div className="clinician-note-draft">
                    <div className="result-head">
                      <span>AI-drafted referral note — review before sending</span>
                      <span className="ai-generated-tag">✨ AI-generated</span>
                    </div>
                    {notice && <span className="degrade-badge">⚠ {notice}</span>}
                    <pre className="clinician-note-text">{rest}</pre>
                  </div>
                );
              })()}
            </div>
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
              {typeof c.vision_output?.confidence === "number" && (
                <span
                  className="timeline-confidence"
                  title={`Vision model confidence: ${Math.round(c.vision_output.confidence * 100)}%`}
                >
                  🔎 {Math.round(c.vision_output.confidence * 100)}%
                </span>
              )}
              <div className="timeline-tags">
                <span className="tag">{SYMPTOM_ICONS.redness} redness: {c.vision_output.redness}</span>
                {c.vision_output.discharge !== "none" && (
                  <span className="tag tag-warn">
                    {SYMPTOM_ICONS.discharge} {c.vision_output.discharge}
                  </span>
                )}
                {c.vision_output.wound_edge_separation && (
                  <span className="tag tag-warn">{SYMPTOM_ICONS.dehiscence} dehiscence</span>
                )}
                {c.symptoms.fever_c && (
                  <span className="tag">{SYMPTOM_ICONS.fever} {c.symptoms.fever_c}°C</span>
                )}
                <span className="tag">{SYMPTOM_ICONS.pain} pain {c.symptoms.pain_level}/10</span>
              </div>
            </div>
          ))}
        </div>
      </div>
      )}

      {checkins.length > 1 && dayOne.photo_url && latest.photo_url && dayOne.id !== latest.id && (
        <div className="card">
          <h3>Day 1 vs. latest</h3>
          <div className="photo-compare">
            <div className="photo-compare-item">
              <img src={dayOne.photo_url} alt="day 1 incision" />
              <span className="muted small">{fmtDate(dayOne.created_at)} · Day 1</span>
            </div>
            <span className="photo-compare-arrow">→</span>
            <div className="photo-compare-item">
              <img src={latest.photo_url} alt="latest incision" />
              <span className="muted small">{fmtDate(latest.created_at)} · Latest</span>
            </div>
          </div>
        </div>
      )}

      {checkins.length > 0 && <CheckinHistoryTable checkins={checkins} />}

      <NurseNotes patientId={patient.id} />
    </div>
  );
}
