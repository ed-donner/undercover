import type { Scores } from "./Improvement";

export function Chart({
  before,
  after,
}: Readonly<{
  before?: Scores | null;
  after?: Scores | null;
}>) {
  const scores = [before, after].filter((item): item is Scores => item != null);
  if (scores.length === 0) {
    return (
      <section className="subpanel">
        <h3>Held-out accuracy and grade</h3>
        <p className="chart-empty">
          Scores appear after the candidate trial completes.
        </p>
      </section>
    );
  }
  const points = scores.map((score, index) => ({
    label: index === 0 ? "Before" : "After",
    x: 42 + index * 180,
    accuracyY: scoreY(score.accuracy),
    gradeY: scoreY((score.grade ?? 0) / 3),
  }));
  const accuracy = points
    .map((point) => `${String(point.x)},${String(point.accuracyY)}`)
    .join(" ");
  const grade = points
    .map((point) => `${String(point.x)},${String(point.gradeY)}`)
    .join(" ");
  return (
    <section className="subpanel">
      <h3>Held-out accuracy and grade</h3>
      <svg
        className="score-chart"
        viewBox="0 0 270 205"
        role="img"
        aria-label="Held-out accuracy and grade before and after the candidate trial"
      >
        <line x1="30" y1="40" x2="30" y2="160" className="chart-axis" />
        <line x1="30" y1="160" x2="250" y2="160" className="chart-axis" />
        <polyline points={accuracy} className="chart-accuracy" />
        <polyline points={grade} className="chart-grade" />
        {points.map((point) => (
          <g key={point.label}>
            <circle
              cx={point.x}
              cy={point.accuracyY}
              r="5"
              className="chart-accuracy-dot"
            />
            <circle
              cx={point.x}
              cy={point.gradeY}
              r="5"
              className="chart-grade-dot"
            />
            <text
              x={point.x}
              y="182"
              textAnchor="middle"
              className="chart-label"
            >
              {point.label}
            </text>
          </g>
        ))}
      </svg>
      <div className="chart-legend">
        <span>
          <i className="legend-accuracy" /> Accuracy
        </span>
        <span>
          <i className="legend-grade" /> Grade (scaled to 0–3)
        </span>
      </div>
    </section>
  );
}

function scoreY(value: number | null | undefined): number {
  return 160 - Math.max(0, Math.min(1, value ?? 0)) * 120;
}

export function Diff({ text }: Readonly<{ text: string }>) {
  return (
    <pre className="unified-diff" aria-label="Unified diff">
      {text.split("\n").map((line, index) => (
        <span className={lineClass(line)} key={`${String(index)}-${line}`}>
          {line}
          {"\n"}
        </span>
      ))}
    </pre>
  );
}

function lineClass(line: string): string {
  if (line.startsWith("+") && !line.startsWith("+++")) return "diff-add";
  if (line.startsWith("-") && !line.startsWith("---")) return "diff-remove";
  if (line.startsWith("@@")) return "diff-hunk";
  return "";
}
