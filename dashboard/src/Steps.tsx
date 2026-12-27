import { useCallback } from "react";
import { listSteps, type Step } from "./api";
import { Loaded } from "./Loaded";
import { usePolling } from "./usePolling";

/** The agent's steps on a claim, refreshed while it works. */
export function Steps({ claimId }: Readonly<{ claimId: string }>) {
  const steps = usePolling(useCallback(() => listSteps(claimId), [claimId]));
  return (
    <Loaded state={steps} what="the agent's steps">
      {(list) =>
        list.length === 0 ? (
          <p className="muted">No steps yet.</p>
        ) : (
          <ol className="steps">
            {list.map((step) => (
              <li key={step.step_id}>
                <StepBody step={step} />
              </li>
            ))}
          </ol>
        )
      }
    </Loaded>
  );
}

function StepBody({ step }: Readonly<{ step: Step }>) {
  if (step.kind === "tool_call") {
    return (
      <>
        <span className="muted">Called </span>
        <code>{step.text}</code>
      </>
    );
  }
  if (step.kind === "tool_result") {
    const split = step.text.indexOf(": ");
    return (
      <details>
        <summary>Result from {step.text.slice(0, split)}</summary>
        <pre>{step.text.slice(split + 2)}</pre>
      </details>
    );
  }
  if (step.kind === "error") return <p className="alert">{step.text}</p>;
  return <p className="message">{step.text}</p>;
}
