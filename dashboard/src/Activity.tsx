import { useCallback } from "react";
import { api } from "./api";
import type { Step } from "./api";
import { formatTime } from "./format";
import { usePoll } from "./usePoll";

const REFRESH_MS = 1000;
const LONG_TEXT = 280;
const PREVIEW = 140;

const KIND_LABELS: Record<Step["kind"], string> = {
  tool_call: "Tool call",
  tool_result: "Result",
  message: "Agent",
  error: "Problem",
  usage: "Usage",
  detective: "Detective",
};

function StepText({ text }: Readonly<{ text: string }>) {
  if (text.length <= LONG_TEXT) return <div className="step-text">{text}</div>;
  return (
    <details className="step-text">
      <summary>{text.slice(0, PREVIEW)}…</summary>
      {text}
    </details>
  );
}

export function Activity({ claimId }: Readonly<{ claimId: string }>) {
  const loadSteps = useCallback(() => api.listSteps(claimId), [claimId]);
  const [steps] = usePoll(loadSteps, REFRESH_MS);
  const latestThread = steps?.at(-1)?.thread_id;
  const shown = steps?.filter((step) => step.thread_id === latestThread) ?? [];

  return (
    <section className="panel" aria-label="Agent activity">
      <h2>Agent activity</h2>
      {shown.length === 0 ? (
        <p className="muted">The agent has not worked on this claim yet.</p>
      ) : (
        <ol className="steps">
          {shown.map((step) => (
            <li key={step.step_id} className={`step step-${step.kind}`}>
              <div className="step-kind">
                {KIND_LABELS[step.kind]}
                <div className="muted">{formatTime(step.recorded_at)}</div>
              </div>
              <StepText text={step.text} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
