import { useEffect, useState } from "react";
import { getCheckins, listAlerts } from "../api";

function fmtWhen(s) {
  return new Date(s).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

// Shows a confirmation once the alert tied to the patient's most recent
// check-in has been acknowledged by a nurse. The timestamp shown is the
// alert's created_at (when it was raised), since that's the only timestamp
// the alert record carries -- there's no separate acknowledged-at field.
export default function CareTeamReviewed({ patientId }) {
  const [reviewedAlert, setReviewedAlert] = useState(null);

  useEffect(() => {
    let cancelled = false;
    getCheckins(patientId)
      .then((checkins) => {
        const latest = checkins[checkins.length - 1];
        if (!latest) return;
        listAlerts("acknowledged")
          .then((alerts) => {
            if (cancelled) return;
            const mine = alerts.find(
              (a) => a.patient_id === patientId && a.checkin_id === latest.id
            );
            setReviewedAlert(mine || null);
          })
          .catch(() => setReviewedAlert(null));
      })
      .catch(() => setReviewedAlert(null));
    return () => {
      cancelled = true;
    };
  }, [patientId]);

  if (!reviewedAlert) return null;

  return (
    <div className="reviewed-banner">
      ✓ Your care team reviewed your last check-in
      <span className="muted small"> · {fmtWhen(reviewedAlert.created_at)}</span>
    </div>
  );
}
