import { getCurrentRun, type Run } from "./api";
import { TodoChip } from "./Chips";
import { when } from "./format";
import { Loaded } from "./Loaded";
import { Panel } from "./Panel";
import { usePolling } from "./usePolling";

/** The agent's current run: its to-do list as it goes, then its summary. */
export function RunPanel() {
  const run = usePolling(getCurrentRun);
  return (
    <div className="run">
      <Panel title="The agent's run">
        <Loaded state={run} what="the agent's run">
          {(data) =>
            data ? (
              <RunView run={data} />
            ) : (
              <p className="muted">The agent has not run yet.</p>
            )
          }
        </Loaded>
      </Panel>
    </div>
  );
}

function RunView({ run }: Readonly<{ run: Run }>) {
  const done = run.todos.filter((todo) => todo.status === "done").length;
  return (
    <>
      <p className="muted">
        {run.finished_at
          ? `Finished ${when(run.finished_at)}`
          : `Started ${when(run.started_at)}`}{" "}
        · up to {run.max_claims} claims · {done} of {run.todos.length} done
      </p>
      {run.todos.length === 0 ? (
        <p className="muted">No to-do list yet.</p>
      ) : (
        <ol className="todos" aria-label="To-do list">
          {run.todos.map((todo) => (
            <li key={todo.content}>
              <TodoChip status={todo.status} />
              {todo.content}
            </li>
          ))}
        </ol>
      )}
      {run.summary && (
        <div className="run-summary">
          <h3>Summary</h3>
          <p>{run.summary}</p>
        </div>
      )}
    </>
  );
}
