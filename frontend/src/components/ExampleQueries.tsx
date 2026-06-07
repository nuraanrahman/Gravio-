interface Props {
  onPick: (question: string) => void;
  busy: boolean;
}

const EXAMPLE_QUERIES = [
  "What is the remote work policy?",
  "How do I apply for expense reimbursement?",
  "How do I reset the device to factory settings?",
  "What are the key findings in section 3 of the report?",
  "Summarize the leave policy",
];

export default function ExampleQueries({ onPick, busy }: Props) {
  return (
    <div className="suggestion-chips">
      {EXAMPLE_QUERIES.map((q) => (
        <button
          key={q}
          type="button"
          className="suggestion-chip"
          disabled={busy}
          onClick={() => onPick(q)}
        >
          {q}
        </button>
      ))}
    </div>
  );
}
