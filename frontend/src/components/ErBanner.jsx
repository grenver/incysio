import { useEffect, useState } from "react";
import { getFollowup } from "../api";

// er_recommended is set ONLY by the deterministic rules in app/followup.py
// (never the LLM -- see ask_question()'s concern_flag, which only ever
// results in a nurse notification, not this banner). Reuses the project's
// existing "not a medical device" disclaimer verbatim from README.md /
// docs/TECHNICAL_DOCUMENTATION.md's Safety & data notes, rather than
// inventing new medical-sounding copy.
export default function ErBanner({ patientId }) {
  const [erRecommended, setErRecommended] = useState(false);

  useEffect(() => {
    getFollowup(patientId)
      .then((f) => setErRecommended(f.er_recommended))
      // Fail closed: never show an unverified "seek care now" banner.
      .catch(() => setErRecommended(false));
  }, [patientId]);

  if (!erRecommended) return null;

  return (
    <div className="er-banner" role="alert">
      <div className="er-banner-title">⚠ Please seek care now</div>
      <p>
        Based on your recent check-ins, your symptoms match a pattern your
        care team wants you to act on right away. Please contact your
        surgical clinic immediately, or go to the nearest emergency room or
        call emergency services if you cannot reach them.
      </p>
      <p className="er-banner-disclaimer">
        This is a hackathon prototype and not a medical device; it is
        decision support, not diagnosis.
      </p>
    </div>
  );
}
