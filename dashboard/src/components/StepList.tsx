import Markdown from "react-markdown";
import type { Step } from "../api";
import { clock } from "../format";

function pretty(content: string): string {
  try {
    return JSON.stringify(JSON.parse(content), null, 2);
  } catch {
    return content;
  }
}

function StepBody({ step }: Readonly<{ step: Step }>) {
  if (step.kind === "tool_call") {
    return (
      <>
        <p className="step-title">
          Called <code>{step.name}</code>
        </p>
        <pre className="step-content">{pretty(step.content)}</pre>
      </>
    );
  }
  if (step.kind === "tool_result") {
    return (
      <details>
        <summary className="step-title">
          Result from <code>{step.name}</code>
        </summary>
        <pre className="step-content">{pretty(step.content)}</pre>
      </details>
    );
  }
  return (
    <>
      <p className="step-title">The agent said</p>
      <div className="step-message">
        <Markdown>{step.content}</Markdown>
      </div>
    </>
  );
}

export function StepList({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel" aria-labelledby="steps-heading">
      <h2 id="steps-heading">The agent's work</h2>
      {steps.length ? (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.step_id} className={`step step-${step.kind}`}>
              <span className="mono quiet step-time">
                {clock(step.created_at)}
              </span>
              <div>
                <StepBody step={step} />
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <p className="quiet">The agent has not started on this claim.</p>
      )}
    </section>
  );
}
