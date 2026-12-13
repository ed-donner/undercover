import type { Run } from "./api";
import { TODO_LABELS } from "./format";

export function RunPanel({ run }: Readonly<{ run: Run | null }>) {
  if (!run) return null;
  const done = run.todos.filter((todo) => todo.status !== "to_do").length;
  return (
    <section className="panel" aria-label="Current run">
      <h2>{run.summary === null ? "Current run" : "Last run"}</h2>
      <p className="muted">
        Started <span className="mono">{run.started_at}</span>, up to {run.cap}{" "}
        {run.cap === 1 ? "claim" : "claims"}.{" "}
        {run.todos.length > 0 &&
          `${String(done)} of ${String(run.todos.length)} items under way or finished.`}
      </p>
      {run.todos.length === 0 ? (
        <p className="muted">The agent has not planned its work yet.</p>
      ) : (
        <ol className="todos">
          {run.todos.map((todo) => (
            <li key={todo.content}>
              <span className={`pill pill-${todo.status}`}>
                {TODO_LABELS[todo.status]}
              </span>
              <span>{todo.content}</span>
            </li>
          ))}
        </ol>
      )}
      {run.summary !== null && <p className="summary">{run.summary}</p>}
    </section>
  );
}
