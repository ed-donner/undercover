import type { AgentRun } from "../api";
import { todoStatusLabel } from "../api";

interface RunTodosPanelProps {
  run: AgentRun | null;
  onSelectClaim: (claimId: string) => void;
}

export function RunTodosPanel({
  run,
  onSelectClaim,
}: Readonly<RunTodosPanelProps>) {
  return (
    <section className="panel todo-panel" aria-label="Queue agent to-do list">
      <div className="todo-header">
        <h2 className="panel-heading" style={{ margin: 0 }}>
          Agent run to-do list
        </h2>
        {run ? (
          <span className="muted mono">
            {run.run_id} · {run.status}
            {run.cap > 0 ? ` · cap ${String(run.cap)}` : ""}
          </span>
        ) : null}
      </div>
      {!run ? (
        <p className="muted">No queue run started yet.</p>
      ) : (
        <>
          {run.summary ? <p>{run.summary}</p> : null}
          {run.todos.length === 0 ? (
            <p className="muted">Waiting for the agent to publish its plan.</p>
          ) : (
            <ul className="todo-list">
              {run.todos.map((item) => (
                <li key={item.id} className="todo-item">
                  <div className="queue-item-top">
                    <button
                      type="button"
                      className="todo-link mono"
                      onClick={() => {
                        onSelectClaim(item.claim_id);
                      }}
                    >
                      {item.claim_id}
                    </button>
                    <span className={`badge todo-${item.status}`}>
                      {todoStatusLabel(item.status)}
                    </span>
                  </div>
                  <span>{item.title}</span>
                  {item.note ? (
                    <span className="muted">{item.note}</span>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
