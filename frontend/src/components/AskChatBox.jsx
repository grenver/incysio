import { useState } from "react";
import { askQuestion } from "../api";

// Stateless Q&A: no message history persistence, just the latest
// question/answer pair. Grounded in the patient's own latest check-in on
// the backend, via the same swappable models_ai provider abstraction used
// for vision/reasoning.
export default function AskChatBox({ patientId }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function onAsk(e) {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await askQuestion(patientId, question);
      setAnswer({ question, text: res.answer });
      setQuestion("");
    } catch (err) {
      setError(err.message || "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h3>Ask about your recovery</h3>
      <p className="muted small">
        General guidance only, based on your latest check-in — not a
        substitute for contacting your care team.
      </p>

      {answer && (
        <div className="chat-exchange">
          <div className="chat-bubble chat-question">{answer.question}</div>
          <div className="chat-bubble chat-answer">{answer.text}</div>
        </div>
      )}

      <form onSubmit={onAsk} className="chat-form">
        <input
          type="text"
          placeholder="e.g. Is some redness normal?"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <button type="submit" disabled={busy || !question.trim()}>
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>

      {error && <p className="error">{error}</p>}
    </div>
  );
}
