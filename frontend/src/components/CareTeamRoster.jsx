import Avatar from "./Avatar";

// Static, for warmth -- not tied to any backend data. A real product would
// pull this from the patient's actual care team assignment.
const ROSTER = [
  { name: "Dr. Elena Ruiz", role: "Attending Surgeon" },
  { name: "Marcus Webb, RN", role: "Post-Op Care Nurse" },
  { name: "Priya Nair, RN", role: "On-Call Nurse" },
];

export default function CareTeamRoster() {
  return (
    <div className="card">
      <h3>Your care team</h3>
      <ul className="roster-list">
        {ROSTER.map((person) => (
          <li key={person.name} className="roster-item">
            <Avatar name={person.name} />
            <div>
              <div className="strong">{person.name}</div>
              <div className="muted small">{person.role}</div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
