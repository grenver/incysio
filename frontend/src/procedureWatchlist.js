// Static mapping: procedure -> short symptom callouts a patient/nurse
// should specifically watch for. Purely presentational context for why the
// check-in form asks what it asks -- not used in any risk calculation
// (that stays in the backend's deterministic risk engine).
const WATCHLIST = {
  "Total knee replacement": ["swelling", "calf pain (clot signs)", "fever", "warmth behind the knee"],
  "Laparoscopic appendectomy": ["fever", "spreading redness", "discharge", "abdominal rigidity"],
  "Cesarean section": ["fever", "heavy bleeding", "spreading redness", "foul-smelling discharge"],
  "Inguinal hernia repair": ["swelling", "wound separation", "fever", "groin pain increasing"],
  "Mastectomy": ["fluid buildup (seroma)", "redness", "fever", "arm swelling"],
};

const DEFAULT_WATCHLIST = ["fever", "spreading redness", "discharge", "increasing pain"];

export function watchlistFor(procedure) {
  return WATCHLIST[procedure] || DEFAULT_WATCHLIST;
}
