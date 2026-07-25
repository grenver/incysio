// Small consistent icon set for symptom/finding indicators, used wherever
// they appear (watchlist tags, timeline tags, history table, check-in
// form). Purely presentational -- not tied to any specific data shape.
export const SYMPTOM_ICONS = {
  fever: "🌡️",
  temperature: "🌡️",
  redness: "🔴",
  "spreading redness": "🔴",
  swelling: "🔺",
  discharge: "💧",
  serous: "💧",
  purulent: "💧",
  pain: "⚡",
  dehiscence: "⚠️",
  "wound separation": "⚠️",
  "wound edge separation": "⚠️",
  clot: "🩸",
  warmth: "♨️",
  odor: "🤢",
};

// Best-effort keyword match against the icon map, for free-text watchlist
// callouts like "calf pain (clot signs)".
export function iconFor(label) {
  const key = label.toLowerCase();
  if (SYMPTOM_ICONS[key]) return SYMPTOM_ICONS[key];
  const match = Object.keys(SYMPTOM_ICONS).find((k) => key.includes(k));
  return match ? SYMPTOM_ICONS[match] : "•";
}
