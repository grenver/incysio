import { useEffect, useState } from "react";
import { listPatients } from "./api";
import CheckinForm from "./components/CheckinForm";
import NurseDashboard from "./components/NurseDashboard";
import LoginScreen from "./components/LoginScreen";
import Spinner from "./components/Spinner";

// Mock auth only: a login screen is cosmetic and routes into the same
// simple role switch underneath. No real accounts for the MVP.
//
// accountType is what the user logged in as ("patient" | "staff") and is
// fixed for the session. role is which view is currently showing -- staff
// can toggle between both (useful for demo flexibility), but a patient
// account can never toggle into the nurse view.
export default function App() {
  const [loggedIn, setLoggedIn] = useState(false);
  const [accountType, setAccountType] = useState(null);
  const [role, setRole] = useState("patient"); // "patient" | "nurse"
  const [patients, setPatients] = useState([]);
  const [patientId, setPatientId] = useState(null);
  const [patientsLoading, setPatientsLoading] = useState(true);
  const [a11yMode, setA11yMode] = useState(false); // larger text + high contrast, patient view only

  useEffect(() => {
    listPatients()
      .then((p) => {
        setPatients(p);
        if (p.length) setPatientId(p[p.length - 1].id);
        setPatientsLoading(false);
      })
      .catch(() => setPatientsLoading(false));
  }, []);

  const activePatient = patients.find((p) => p.id === Number(patientId));

  function logout() {
    setLoggedIn(false);
    setAccountType(null);
    setRole("patient");
  }

  if (!loggedIn) {
    return (
      <LoginScreen
        onLogin={(chosenAccountType) => {
          setAccountType(chosenAccountType);
          setRole(chosenAccountType === "staff" ? "nurse" : "patient");
          setLoggedIn(true);
        }}
      />
    );
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">✚</span>
          <div>
            <div className="brand-name">Post-Op Recovery Assistant</div>
            <div className="brand-sub">Wound photo monitoring · demo</div>
          </div>
        </div>
        <div className="topbar-right">
          {accountType === "staff" && (
            <div className="role-switch">
              <button
                className={role === "patient" ? "active" : ""}
                onClick={() => setRole("patient")}
              >
                Patient
              </button>
              <button
                className={role === "nurse" ? "active" : ""}
                onClick={() => setRole("nurse")}
              >
                Nurse
              </button>
            </div>
          )}
          <button className="link" onClick={logout}>
            Log out
          </button>
        </div>
      </header>

      <main className="content">
        {patientsLoading ? (
          <Spinner label="Loading…" />
        ) : role === "patient" ? (
          <div className={`patient-view ${a11yMode ? "a11y-mode" : ""}`}>
            <div className="patient-view-controls">
              <label className="patient-picker muted small">
                Signed in as (mock):{" "}
                <select
                  value={patientId ?? ""}
                  onChange={(e) => setPatientId(e.target.value)}
                >
                  {patients.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className={`a11y-toggle ${a11yMode ? "active" : ""}`}
                onClick={() => setA11yMode((v) => !v)}
                aria-pressed={a11yMode}
              >
                {a11yMode ? "✓ " : ""}Larger text / high contrast
              </button>
            </div>
            {activePatient && <CheckinForm patient={activePatient} />}
          </div>
        ) : (
          <NurseDashboard />
        )}
      </main>
    </div>
  );
}
