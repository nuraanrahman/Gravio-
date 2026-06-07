import ReactMarkdown from "react-markdown";
import type { QueryResponse } from "../types";
import GroundingBadge from "./GroundingBadge";
import Sources from "./Sources";

export default function AnswerCard({ result }: { result: QueryResponse }) {
  return (
    <div className="answer-card">
      <div className="answer-meta">
        <GroundingBadge grade={result.grounding_grade} />
        <span className="latency">{result.latency_ms} ms</span>
        {result.used_web_search && <span className="badge badge-web">🌐 used web search fallback</span>}
      </div>
      <div className="answer-body">
        <ReactMarkdown>{result.answer}</ReactMarkdown>
      </div>
      <Sources sources={result.sources} />
    </div>
  );
}
