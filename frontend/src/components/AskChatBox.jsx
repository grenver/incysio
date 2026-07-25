import { useEffect, useState } from "react";
import { askQuestion, getQaHistory } from "../api";
import { splitDegradeNotice } from "../aiDegrade";

// Grounded in the patient's own latest check-in on the backend, via the
// same swappable models_ai provider abstraction used for vision/reasoning.
// Loads persisted Q&A history on mount (qa_messages table, see main.py) so
// the thread survives a reload instead of starting empty every time; the
// backend also feeds a bounded window of this same history back into
// ask_question() as prompt context.
export default function AskChatBox({ patientId }) {
  const [question, setQuestion] = useState("");
  const [exchanges, setExchanges] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setExchanges([]);
    getQaHistory(patientId)
      .then((history) => {
        setExchanges(history.map((h) => ({ question: h.question, text: h.answer })));
      })
      .catch(() => {});
  }, [patientId]);

  async function onAsk(e) {
    e.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const res = await askQuestion(patientId, question);
      setExchanges((prev) => [...prev, { question, text: res.answer }]);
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

      {exchanges.length > 0 && (
        <div className="chat-thread">
          {exchanges.map((ex, i) => {
            const { notice, rest } = splitDegradeNotice(ex.text);
            return (
              <div className="chat-exchange" key={i}>
                <div className="chat-bubble chat-question">{ex.question}</div>
                <div className="chat-bubble chat-answer">
                  {notice && <span className="degrade-badge">⚠ {notice}</span>}
                  <span className="ai-generated-tag">✨ AI-generated</span>
                  {rest}
                </div>
              </div>
            );
          })}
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
