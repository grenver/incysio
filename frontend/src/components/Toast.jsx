import { useEffect } from "react";

// Simple auto-dismissing confirmation toast. No stacking/queueing needed
// for this app's scale -- one message at a time is plenty.
export default function Toast({ message, onDone, duration = 3500 }) {
  useEffect(() => {
    if (!message) return;
    const t = setTimeout(onDone, duration);
    return () => clearTimeout(t);
  }, [message, onDone, duration]);

  if (!message) return null;

  return (
    <div className="toast" role="status">
      <span>✓</span> {message}
    </div>
  );
}
