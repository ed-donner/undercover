import { type Step, useApi } from "./api";
import { time } from "./format";

export function Steps({
  claimId,
  working,
}: Readonly<{ claimId: string; working: boolean }>) {
  const { data: steps } = useApi<Step[]>(`/api/claims/${claimId}/steps`, 1500);

  return (
    <section className="panel" aria-label="Agent's steps">
      <h2>
        The agent's steps {working && <span className="working">Working</span>}
      </h2>
      {steps?.length ? (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.id} className={`step step-${step.kind}`}>
              <span className="mono muted">{time(step.created_at)}</span>
              <span>{step.text}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">The agent hasn't worked on this claim yet.</p>
      )}
    </section>
  );
}
