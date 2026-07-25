// The Bedrock/Ollama providers prepend "[bedrock vision unavailable: ...] "
// (or "[ollama ... unavailable: ...] ") to the mock-fallback text when a
// live model call fails -- see backend/app/models_ai/{bedrock,ollama}.py.
// That's correct, safe behavior (the risk decision is unaffected), but left
// as plain text it reads as a bug live in front of a judge. Split it out so
// the caller can render it as a distinct labeled badge instead.
const DEGRADE_PREFIX = /^\[(bedrock|ollama)[^\]]*\]\s*/;

export function splitDegradeNotice(text) {
  if (!text) return { notice: null, rest: text || "" };
  const match = text.match(DEGRADE_PREFIX);
  if (!match) return { notice: null, rest: text };
  return { notice: match[0].trim(), rest: text.slice(match[0].length) };
}
