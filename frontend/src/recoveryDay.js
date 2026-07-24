// Pure frontend calculation: "Day N post-op" from a patient's surgery_date.
// Day 1 is the day of surgery itself.
export function recoveryDay(surgeryDate) {
  if (!surgeryDate) return null;
  const surgery = new Date(surgeryDate);
  const now = new Date();
  const msPerDay = 24 * 60 * 60 * 1000;
  const days = Math.floor((now.setHours(0, 0, 0, 0) - surgery.setHours(0, 0, 0, 0)) / msPerDay);
  return days + 1;
}
