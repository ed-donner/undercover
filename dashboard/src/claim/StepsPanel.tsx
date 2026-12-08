import type { Step } from "../api";

const kindLabels: Record<string, string> = {
  thinking: "Agent",
  tool_call: "Calls",
  tool_result: "Result",
  read: "Read",
  error: "Error",
};

export function ReadPanel({ steps }: Readonly<{ steps: Step[] }>) {
  const reads = steps.filter((step) => step.kind === "read");
  return (
    <section className="panel">
      <h2>What the agent read</h2>
      {reads.length === 0 ? (
        <p className="note">The agent has not read any sections yet.</p>
      ) : (
        <ul className="reads">
          {reads.map((step, index) => (
            <li key={index}>{step.text}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function StepsPanel({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel">
      <h2>What the agent did</h2>
      {steps.length === 0 ? (
        <p className="note">The agent has not started on this claim.</p>
      ) : (
        <ol className="steps">
          {steps.map((step, index) => (
            <li key={index} className={`step step-${step.kind}`}>
              <span className="step-kind">
                {kindLabels[step.kind] ?? step.kind}
              </span>
              <span
                className={step.kind === "thinking" ? "" : "mono step-text"}
              >
                {step.text}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
