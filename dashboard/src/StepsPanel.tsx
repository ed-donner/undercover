import type { Step } from "./api";
import { time } from "./format";
import { describeStep } from "./steps";

export function StepsPanel({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel" aria-labelledby="steps-heading">
      <h2 id="steps-heading">The agent's steps</h2>
      {steps.length === 0 ? (
        <p className="muted">No steps yet.</p>
      ) : (
        <ol className="steps" aria-label="Steps">
          {steps.map((step) => {
            const view = describeStep(step);
            return (
              <li key={step.step_id} className={`step step-${step.kind}`}>
                <span className="step-time mono">{time(step.created_at)}</span>
                <div>
                  <span
                    className={
                      view.refused ? "step-title refused" : "step-title"
                    }
                  >
                    {view.title}
                  </span>
                  {view.text && <p className="step-text">{view.text}</p>}
                  {view.details && (
                    <details>
                      <summary>Show</summary>
                      <pre>{view.details}</pre>
                    </details>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
