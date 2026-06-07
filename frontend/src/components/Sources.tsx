import type { SourceCitation } from "../types";

export default function Sources({ sources }: { sources: SourceCitation[] }) {
  if (sources.length === 0) return null;

  return (
    <div className="sources">
      <h3>Sources</h3>
      <ol>
        {sources.map((s) => (
          <li key={s.n}>
            <span className="source-label">
              [{s.n}] {s.from_web ? "🌐 " : "📄 "}
              {s.source_file}
              {s.section_header ? ` — ${s.section_header}` : ""}
            </span>
            <p className="source-preview">{s.preview}…</p>
          </li>
        ))}
      </ol>
    </div>
  );
}
