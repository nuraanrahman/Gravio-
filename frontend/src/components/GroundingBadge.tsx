import type { GroundingGrade } from "../types";

const LABELS: Record<GroundingGrade, { text: string; className: string }> = {
  grounded: { text: "✓ Grounded — every claim checked against your documents", className: "badge badge-grounded" },
  hallucinated: { text: "⚠ Possibly ungrounded — answer may include unsupported claims", className: "badge badge-hallucinated" },
  refused: { text: "✕ Refused — no reliable answer found in your documents", className: "badge badge-refused" },
};

export default function GroundingBadge({ grade }: { grade: GroundingGrade }) {
  const { text, className } = LABELS[grade];
  return <span className={className}>{text}</span>;
}
