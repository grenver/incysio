import { useState } from "react";

// Cosmetic only: no validation, no backend call. Exists to visually
// acknowledge that patient vs. staff are different accounts in a real
// product, even though the backend still has just one mock role switch
// underneath. Submitting either tab routes into that same existing state.
export default function LoginScreen({ onLogin }) {
  const [tab, setTab] = useState("patient"); // "patient" | "staff"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  function onSubmit(e) {
    e.preventDefault();
    onLogin(tab === "staff" ? "nurse" : "patient");
  }

  return (
    <div className="login-screen">
      <div className="login-card card">
        <div className="brand login-brand">
          <span className="logo">✚</span>
          <div>
            <div className="brand-name">Post-Op Recovery Assistant</div>
            <div className="brand-sub">Wound photo monitoring · demo</div>
          </div>
        </div>

        <div className="role-switch login-tabs">
          <button
            type="button"
            className={tab === "patient" ? "active" : ""}
            onClick={() => setTab("patient")}
          >
            Patient Login
          </button>
          <button
            type="button"
            className={tab === "staff" ? "active" : ""}
            onClick={() => setTab("staff")}
          >
            Staff Login
          </button>
        </div>

        <form onSubmit={onSubmit} className="checkin-form">
          <label>
            Email
            <input
              type="email"
              placeholder={tab === "staff" ? "nurse@hospital.example" : "you@example.com"}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button type="submit">
            {tab === "staff" ? "Sign in as staff" : "Sign in"}
          </button>
        </form>

        <p className="muted small login-note">
          Demo only — no real account system yet. Any email/password signs
          you in as a {tab === "staff" ? "nurse" : "patient"}.
        </p>
      </div>
    </div>
  );
}
