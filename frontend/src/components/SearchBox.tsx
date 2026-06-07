import { useState, type FormEvent } from "react";

interface Props {
  onAsk: (question: string) => void;
  busy: boolean;
}

export default function SearchBox({ onAsk, busy }: Props) {
  const [question, setQuestion] = useState("");

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q || busy) return;
    onAsk(q);
  }

  return (
    <form className="search-box" onSubmit={onSubmit}>
      <input
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder="Ask a question about your documents…"
        disabled={busy}
      />
      <button type="submit" disabled={busy || !question.trim()}>
        {busy ? "Thinking…" : "Ask"}
      </button>
    </form>
  );
}
