import { useCallback } from "react";
import { fetchSteps, type Step } from "./api";
import { time } from "./format";
import { POLL_MS, useApi } from "./useApi";

const TOOL_LABELS: Record<string, string> = {
  get_claim: "Read the claim",
  get_policy: "Read the policy",
  get_claim_history: "Read the claim history",
  get_policy_wording: "Read the policy wording",
  record_decision: "Record the decision",
  pay_claim: "Pay the claim",
};

function StepBody({ step }: Readonly<{ step: Step }>) {
  switch (step.kind) {
    case "tool_call":
      return (
        <>
          <strong>{TOOL_LABELS[step.title] ?? step.title}</strong>{" "}
          <span className="mono muted">{step.title}</span>
          <pre className="mono detail">{step.detail}</pre>
        </>
      );
    case "tool_result":
      return step.detail.startsWith("Refused") ? (
        <p className="alert">
          The backend refused {step.title}: {step.detail}
        </p>
      ) : (
        <details>
          <summary>
            What <span className="mono">{step.title}</span> returned
          </summary>
          <pre className="mono detail">{step.detail}</pre>
        </details>
      );
    case "message":
      return (
        <>
          <strong>The agent says</strong>
          <p>{step.detail}</p>
        </>
      );
    case "error":
      return (
        <p className="alert">
          {step.title}: {step.detail}
        </p>
      );
  }
}

export function StepsPanel({ claimId }: Readonly<{ claimId: string }>) {
  const load = useCallback(() => fetchSteps(claimId), [claimId]);
  const { data: steps } = useApi(load, POLL_MS);

  return (
    <section className="panel" aria-labelledby="the-steps">
      <h2 id="the-steps">The agent's steps</h2>
      {steps?.length === 0 && (
        <p className="muted">The agent hasn't worked this claim yet.</p>
      )}
      {steps && steps.length > 0 && (
        <ol className="steps" aria-label="Steps">
          {steps.map((step) => (
            <li key={step.step_id}>
              <span className="muted step-time">{time(step.created_at)}</span>
              <StepBody step={step} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
