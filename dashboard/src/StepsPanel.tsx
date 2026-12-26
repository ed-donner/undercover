import { useState } from "react";
import type { Step } from "./types";
import { useApi } from "./useApi";

const SHORT = 240;

const KIND_LABELS: Record<Step["kind"], string> = {
  tool_call: "Calls",
  tool_result: "Gets back",
  message: "Says",
};

function runs(steps: Step[]): Step[][] {
  const grouped: Step[][] = [];
  for (const step of steps) {
    const last = grouped.at(-1);
    if (last?.[0].thread_id === step.thread_id) last.push(step);
    else grouped.push([step]);
  }
  return grouped;
}

function StepText({ text }: Readonly<{ text: string }>) {
  const [open, setOpen] = useState(false);
  const long = text.length > SHORT;
  return (
    <>
      <pre className="step-text">
        {long && !open ? `${text.slice(0, SHORT)}...` : text}
      </pre>
      {long && (
        <button
          type="button"
          className="link-button"
          aria-expanded={open}
          onClick={() => {
            setOpen(!open);
          }}
        >
          {open ? "Show less" : "Show all"}
        </button>
      )}
    </>
  );
}

export function StepsPanel({
  claimId,
  live,
}: Readonly<{ claimId: string; live: boolean }>) {
  const { data: steps } = useApi<Step[]>(`/api/claims/${claimId}/steps`, live);
  return (
    <section className="panel" aria-labelledby="steps-heading">
      <h2 id="steps-heading">What the agent did</h2>
      {steps?.length ? (
        runs(steps).map((run) => (
          <div key={run[0].thread_id} className="run">
            <h3>
              Run <span className="mono">{run[0].thread_id}</span>
            </h3>
            <ol className="steps">
              {run.map((step) => (
                <li key={step.step_id} className={`step step-${step.kind}`}>
                  <span className="step-kind">{KIND_LABELS[step.kind]}</span>
                  <StepText text={step.text} />
                </li>
              ))}
            </ol>
          </div>
        ))
      ) : (
        <p className="muted">The agent has not worked this claim yet.</p>
      )}
    </section>
  );
}
