import { useState } from "react";
import type { SyntheticEvent } from "react";
import { api } from "./api";
import type { Run } from "./api";
import { TODO_LABELS, errorMessage, formatTime } from "./format";
import { usePoll } from "./usePoll";

const REFRESH_MS = 1500;

const RUN_LABELS: Record<Run["status"], string> = {
  running: "Running",
  finished: "Finished",
  failed: "Failed",
};

function RunQueueForm({
  waiting,
  latest,
  onStarted,
}: Readonly<{
  waiting: number;
  latest: Run | null | undefined;
  onStarted: () => void;
}>) {
  const [cap, setCap] = useState("");
  const [starting, setStarting] = useState(false);
  const [startedId, setStartedId] = useState<string>();
  const [error, setError] = useState<string>();
  const claims = cap === "" ? waiting : Number(cap);
  // From the first click until the panel shows the run it started, and then
  // for as long as that run is going, the button stays off. Once the panel has
  // shown the run, the button lets go of it, so a reset that deletes the run
  // cannot leave the button waiting for a run that will never appear.
  if (startedId !== undefined && latest?.run_id === startedId) {
    setStartedId(undefined);
  }
  const awaitingRun = startedId !== undefined && latest?.run_id !== startedId;
  const busy = starting || awaitingRun || latest?.status === "running";

  const start = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (busy) return;
    setStarting(true);
    setError(undefined);
    api
      .runQueue(claims)
      .then((run) => {
        setStartedId(run.run_id);
        onStarted();
      })
      .catch((reason: unknown) => {
        setError(errorMessage(reason));
      })
      .finally(() => {
        setStarting(false);
      });
  };

  return (
    <form className="run-form" aria-label="Run the queue" onSubmit={start}>
      <label>
        Claims to work{" "}
        <input
          type="number"
          min={1}
          max={waiting}
          value={cap}
          placeholder={String(waiting)}
          onChange={(event) => {
            setCap(event.target.value);
          }}
        />
      </label>
      <button type="submit" disabled={busy || claims < 1}>
        {starting || awaitingRun ? "Starting the run" : "Run the queue"}
      </button>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}

function RunDetails({ run }: Readonly<{ run: Run }>) {
  const done = run.todos.filter((todo) => todo.status === "done").length;
  return (
    <>
      <p className="muted">
        {RUN_LABELS[run.status]}, capped at {run.cap} claims, started at{" "}
        {formatTime(run.started_at)}.
        {run.todos.length > 0 &&
          ` ${String(done)} of ${String(run.todos.length)} done.`}
      </p>
      {run.todos.length > 0 && (
        <ol className="todos" aria-label="To-do list">
          {run.todos.map((todo) => (
            <li key={todo.claim_id ?? todo.task} className="todo">
              <span className={`badge todo-${todo.status}`}>
                {TODO_LABELS[todo.status]}
              </span>
              {todo.claim_id ? (
                <a href={`#/claims/${todo.claim_id}`}>{todo.task}</a>
              ) : (
                <span>{todo.task}</span>
              )}
            </li>
          ))}
        </ol>
      )}
      {run.summary && (
        <details className="run-summary">
          <summary>
            {run.status === "failed"
              ? "Why the run failed"
              : "Summary for the handlers"}
          </summary>
          <p className={run.status === "failed" ? "summary error" : "summary"}>
            {run.summary}
          </p>
        </details>
      )}
    </>
  );
}

export function RunPanel({ waiting }: Readonly<{ waiting: number }>) {
  const [run, refresh] = usePoll(api.getLatestRun, REFRESH_MS);

  return (
    <section className="panel" aria-label="Agent run">
      <div className="run-header">
        <h2>Agent run</h2>
        <RunQueueForm waiting={waiting} latest={run} onStarted={refresh} />
      </div>
      {run ? (
        <RunDetails run={run} />
      ) : (
        <p className="muted">The agent has not run the queue yet.</p>
      )}
    </section>
  );
}
