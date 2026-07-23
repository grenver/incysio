export default function RiskBadge({ level, score }) {
  const lvl = (level || "low").toLowerCase();
  return (
    <span className={`risk-badge risk-${lvl}`}>
      {lvl.toUpperCase()}
      {typeof score === "number" ? ` · ${score}` : ""}
    </span>
  );
}
