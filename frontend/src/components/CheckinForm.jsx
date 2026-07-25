import { useRef, useState } from "react";
import { submitCheckin } from "../api";
import RiskGauge from "./RiskGauge";
import WatchlistTags from "./WatchlistTags";
import Toast from "./Toast";
import AskChatBox from "./AskChatBox";
import LatestNote from "./LatestNote";
import CareTeamMessageBox from "./CareTeamMessageBox";
import CareTeamReviewed from "./CareTeamReviewed";
import CareTeamRoster from "./CareTeamRoster";
import DischargeInfo from "./DischargeInfo";
import MedicationChecklist from "./MedicationChecklist";
import ErBanner from "./ErBanner";
import { recoveryDay } from "../recoveryDay";
import { SYMPTOM_ICONS } from "../symptomIcons";

export default function CheckinForm({ patient }) {
  const [pain, setPain] = useState(3);
  const [feverC, setFeverC] = useState("");
  const [discharge, setDischarge] = useState(false);
  const [spreading, setSpreading] = useState(false);
  const [warmth, setWarmth] = useState(false);
  const [foulOdor, setFoulOdor] = useState(false);
  const [notes, setNotes] = useState("");
  const [photo, setPhoto] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [toast, setToast] = useState(null);
  const fileInputRef = useRef(null);

  function onPhoto(e) {
    const f = e.target.files?.[0] || null;
    setPhoto(f);
    setPreview(f ? URL.createObjectURL(f) : null);
  }

  function onClearPhoto() {
    setPhoto(null);
    setPreview(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  async function onSubmit(e) {
    e.preventDefault();
    setError(null);

    if (feverC !== "" && (Number(feverC) < 25 || Number(feverC) > 45)) {
      setError("Temperature must be between 25°C and 45°C.");
      return;
    }

    setBusy(true);
    setResult(null);
    try {
      const symptoms = {
        pain_level: Number(pain),
        fever_c: feverC === "" ? null : Number(feverC),
        discharge_reported: discharge,
        redness_spreading_reported: spreading,
        warmth_reported: warmth,
        foul_odor_reported: foulOdor,
        notes,
      };
      const res = await submitCheckin(patient.id, symptoms, photo);
      setResult(res);
      setToast("Check-in submitted successfully.");
    } catch (err) {
      setError(err.message || "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
    <ErBanner patientId={patient.id} />
    <CareTeamReviewed patientId={patient.id} />
    <LatestNote patientId={patient.id} />
    <DischargeInfo patientId={patient.id} />
    <MedicationChecklist patientId={patient.id} />
    <div className="card">
      <h2>Daily check-in</h2>
      <p className="muted">
        {patient.name} · {patient.procedure}
        {patient.surgery_date && (
          <span className="day-counter"> · Day {recoveryDay(patient.surgery_date)} post-op</span>
        )}
      </p>
      <WatchlistTags procedure={patient.procedure} />

      <form onSubmit={onSubmit} className="checkin-form">
        <label className="photo-dropzone-label">
          Photo of your incision
          <div className="photo-dropzone">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              onChange={onPhoto}
              className="photo-dropzone-input"
            />
            <span className="photo-dropzone-visual">
              {preview ? "📷 Change photo" : "📷 Take or choose a photo"}
            </span>
          </div>
        </label>
        {preview && (
          <div className="preview-wrap">
            <img className="preview" src={preview} alt="incision preview" />
            <button
              type="button"
              className="preview-clear"
              aria-label="Remove selected photo"
              onClick={onClearPhoto}
            >
              ✕
            </button>
          </div>
        )}

        <label>
          {SYMPTOM_ICONS.pain} Pain level: <strong>{pain}/10</strong>
          <input
            type="range"
            min="0"
            max="10"
            value={pain}
            onChange={(e) => setPain(e.target.value)}
          />
        </label>

        <label>
          {SYMPTOM_ICONS.fever} Temperature (°C, optional)
          <input
            type="number"
            step="0.1"
            min="25"
            max="45"
            placeholder="e.g. 37.2"
            value={feverC}
            onChange={(e) => setFeverC(e.target.value)}
          />
          {feverC !== "" && (Number(feverC) < 25 || Number(feverC) > 45) && (
            <span className="field-error">Enter a value between 25°C and 45°C.</span>
          )}
        </label>

        <label className="checkbox">
          <input
            type="checkbox"
            checked={discharge}
            onChange={(e) => setDischarge(e.target.checked)}
          />
          {SYMPTOM_ICONS.discharge} I noticed discharge / drainage
        </label>

        <label className="checkbox">
          <input
            type="checkbox"
            checked={spreading}
            onChange={(e) => setSpreading(e.target.checked)}
          />
          {SYMPTOM_ICONS.redness} The redness seems to be spreading
        </label>

        <label className="checkbox">
          <input
            type="checkbox"
            checked={warmth}
            onChange={(e) => setWarmth(e.target.checked)}
          />
          {SYMPTOM_ICONS.warmth} The area around my incision feels warm
        </label>

        <label className="checkbox">
          <input
            type="checkbox"
            checked={foulOdor}
            onChange={(e) => setFoulOdor(e.target.checked)}
          />
          {SYMPTOM_ICONS.odor} The discharge has a foul smell
        </label>

        <label>
          Anything else? (optional)
          <textarea
            rows="2"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>

        <button type="submit" disabled={busy}>
          {busy ? "Analyzing…" : "Submit check-in"}
        </button>
      </form>

      {error && <p className="error">{error}</p>}

      {result && (
        <div className={`result result-${result.risk_level}`}>
          <div className="result-head">
            <span>Assessment</span>
            <span className="rule-engine-tag" title="The low/medium/high decision is made by a deterministic rule engine, not the LLM.">
              ⚙ Rule-engine decision
            </span>
          </div>
          <RiskGauge level={result.risk_level} score={result.risk_score} />
          <p className="patient-message">
            <span className="ai-generated-tag">✨ AI-generated</span>
            {result.patient_message}
          </p>
          {result.risk_level !== "low" && (
            <p className="muted small">
              A nurse has been notified and will review your photo.
            </p>
          )}
        </div>
      )}
      <Toast message={toast} onDone={() => setToast(null)} />
    </div>
    <AskChatBox patientId={patient.id} />
    <CareTeamMessageBox patientId={patient.id} />
    <CareTeamRoster />
    </>
  );
}
