import { useState } from "react";
import type { Run } from "./App";

const money = (amount: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    amount,
  );

export function RunPlanView({
  run,
  startDispatch,
}: Readonly<{
  run: Run | null;
  startDispatch: (concurrency: number) => void;
}>) {
  const [concurrency, setConcurrency] = useState(3);
  return (
    <div className="run-plan" aria-label="Current agent run">
      <h3>Dispatch</h3>
      <label>
        Claim agents at once
        <input
          aria-label="Claim agents at once"
          type="number"
          min={1}
          max={25}
          value={concurrency}
          onChange={(event) => {
            setConcurrency(
              Math.max(1, Math.min(25, Number(event.target.value))),
            );
          }}
        />
      </label>
      <button
        onClick={() => {
          startDispatch(concurrency);
        }}
        disabled={run?.status === "in_progress"}
      >
        Start dispatch
      </button>
      {run && (
        <>
          {run.summary && <p>{run.summary}</p>}
          {run.stop_reason && <p role="status">{run.stop_reason}</p>}
          {run.model_cost !== undefined && (
            <p>Model cost: {money(run.model_cost)}</p>
          )}
          {run.work_seconds !== undefined && (
            <p>Work time: {run.work_seconds.toFixed(1)} seconds</p>
          )}
          <ol>
            {run.items.map((item) => (
              <li key={item.claim_id}>
                <span>
                  {item.claim_id}: {item.description}
                </span>
                <span className={`status ${item.status}`}>
                  {item.status.replaceAll("_", " ")}
                </span>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
