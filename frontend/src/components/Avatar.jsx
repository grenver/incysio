// Deterministic color from name so the same patient always gets the same
// badge color across renders/sessions, without storing anything.
const PALETTE = ["#0e7c7b", "#7c3aed", "#0369a1", "#b45309", "#be123c", "#4d7c0f"];

function colorFor(name) {
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = name.charCodeAt(i) + ((hash << 5) - hash);
  return PALETTE[Math.abs(hash) % PALETTE.length];
}

function initialsFor(name) {
  const parts = name.trim().split(/\s+/);
  const first = parts[0]?.[0] || "";
  const last = parts.length > 1 ? parts[parts.length - 1][0] : "";
  return (first + last).toUpperCase();
}

export default function Avatar({ name }) {
  return (
    <span className="avatar" style={{ background: colorFor(name) }}>
      {initialsFor(name)}
    </span>
  );
}
