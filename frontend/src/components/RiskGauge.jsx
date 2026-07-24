import { useEffect, useState } from "react";

const RADIUS = 80;
const CIRCUMFERENCE = Math.PI * RADIUS; // half-circle arc length

function colorFor(score) {
  if (score >= 60) return "var(--high)";
  if (score >= 30) return "var(--medium)";
  return "var(--low)";
}

// Animated semicircle gauge, 0-100, color-transitioning by risk band.
// Used where a risk assessment is the visual focal point (PatientDetail's
// latest-assessment card, the check-in submission result) -- the compact
// RiskBadge stays as-is everywhere else (table rows, timeline tags,
// history table), where a gauge wouldn't fit.
export default function RiskGauge({ level, score }) {
  const [animatedScore, setAnimatedScore] = useState(0);
  const clamped = Math.max(0, Math.min(100, score ?? 0));

  useEffect(() => {
    const raf = requestAnimationFrame(() => setAnimatedScore(clamped));
    return () => cancelAnimationFrame(raf);
  }, [clamped]);

  const offset = CIRCUMFERENCE - (animatedScore / 100) * CIRCUMFERENCE;

  return (
    <div className="risk-gauge">
      <svg viewBox="0 0 200 110" className="risk-gauge-svg">
        <path
          d="M 20 100 A 80 80 0 0 1 180 100"
          fill="none"
          stroke="var(--border)"
          strokeWidth="16"
          strokeLinecap="round"
        />
        <path
          d="M 20 100 A 80 80 0 0 1 180 100"
          fill="none"
          stroke={colorFor(clamped)}
          strokeWidth="16"
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          strokeDashoffset={offset}
          className="risk-gauge-arc"
        />
      </svg>
      <div className="risk-gauge-label">
        <span className="risk-gauge-score">{clamped}</span>
        <span className="risk-gauge-level">{(level || "").toUpperCase()}</span>
      </div>
    </div>
  );
}
