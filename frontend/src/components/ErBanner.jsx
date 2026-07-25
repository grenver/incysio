import { useEffect, useState } from "react";
import { getFollowup, reportFollowupCheckFailure } from "../api";

// er_recommended is set ONLY by the deterministic rules in app/followup.py
// (never the LLM -- see ask_question()'s concern_flag, which only ever
// results in a nurse notification, not this banner). Reuses the project's
// existing "not a medical device" disclaimer verbatim from README.md /
// docs/TECHNICAL_DOCUMENTATION.md's Safety & data notes, rather than
// inventing new medical-sounding copy.
//
// Fetch-failure behaviour is fail-SAFE, not fail-closed: one retry with
// backoff, and if that also fails we tell the patient we couldn't verify
// their status and name the red-flag symptoms that warrant contacting the
// clinic regardless. Rendering nothing would be indistinguishable from "you
// are fine", which is the wrong default for the one screen whose job is to
// catch a deteriorating patient. The fallback deliberately does NOT claim an
// ER visit is recommended -- we don't know that -- it just refuses to imply
// the opposite. The failure is also reported to the backend so a nurse sees
// that the check never ran (app/client_events.py).
const RETRY_DELAY_MS = 1200;

export default function ErBanner({ patientId }) {
  const [erRecommended, setErRecommended] = useState(false);
  // Holds the patient the "couldn't verify" state applies to, rather than a
  // bare boolean we'd have to reset synchronously at the top of the effect --
  // that reset is exactly what react-hooks/set-state-in-effect flags, and
  // scoping by id also stops one patient's failure leaking onto the next.
  const [unverifiedFor, setUnverifiedFor] = useState(null);
  const unverified = unverifiedFor === patientId;

  useEffect(() => {
    let cancelled = false;

    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

    async function check() {
      try {
        const f = await getFollowup(patientId);
        if (!cancelled) {
          setErRecommended(f.er_recommended);
          setUnverifiedFor(null);
        }
        return;
      } catch {
        // First attempt failed -- most likely a transient blip. Back off once.
      }

      await wait(RETRY_DELAY_MS);
      if (cancelled) return;

      try {
        const f = await getFollowup(patientId);
        if (!cancelled) {
          setErRecommended(f.er_recommended);
          setUnverifiedFor(null);
        }
      } catch {
        if (cancelled) return;
        setErRecommended(false);
        setUnverifiedFor(patientId);
        // Best-effort: if this also fails there's nothing further the client
        // can do, and it must not surface as an unhandled rejection.
        reportFollowupCheckFailure(patientId).catch(() => {});
      }
    }

    check();
    return () => {
      cancelled = true;
    };
  }, [patientId]);

  if (unverified) {
    return (
      <div className="er-banner er-banner-unverified" role="status">
        <div className="er-banner-title">Couldn&apos;t check your status</div>
        <p>
          We couldn&apos;t reach your care record just now, so we can&apos;t
          confirm whether anything needs attention. Your care team has been
          notified that this check didn&apos;t run.
        </p>
        <p>
          <strong>Contact your surgical clinic now if you have any of these:</strong>{" "}
          your wound is opening or splitting apart, a fever of 38&nbsp;°C
          (100.4&nbsp;°F) or higher, or pain that is severe or suddenly worse.
          If you cannot reach them, go to the nearest emergency room or call
          emergency services.
        </p>
        <p className="er-banner-disclaimer">
          This is a hackathon prototype and not a medical device; it is
          decision support, not diagnosis.
        </p>
      </div>
    );
  }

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
