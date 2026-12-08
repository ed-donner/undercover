import type { Run, Todo } from "../api";
import { dateTime, todoLabels } from "../format";

function TodoItem({ todo }: Readonly<{ todo: Todo }>) {
  return (
    <li className="todo">
      <span className={`badge todo-${todo.status}`}>
        {todoLabels[todo.status]}
      </span>
      <span>{todo.text}</span>
    </li>
  );
}

function RunDetails({ run }: Readonly<{ run: Run }>) {
  return (
    <>
      <p className="note">
        Up to {run.cap} claims, started {dateTime(run.started_at)}.{" "}
        {run.finished_at
          ? `Finished ${dateTime(run.finished_at)}.`
          : "The agent is working."}
      </p>
      {run.todos.length === 0 ? (
        <p className="note">The agent has not planned its work yet.</p>
      ) : (
        <ol className="todos" aria-label="To-do list">
          {run.todos.map((todo) => (
            <TodoItem key={todo.claim_id} todo={todo} />
          ))}
        </ol>
      )}
      {run.summary && (
        <>
          <h3>Summary</h3>
          <p className="summary">{run.summary}</p>
        </>
      )}
    </>
  );
}

export function RunPanel({ run }: Readonly<{ run: Run | null | undefined }>) {
  return (
    <section className="panel">
      <h2>Current run</h2>
      {run ? <RunDetails run={run} /> : <p className="note">No run yet.</p>}
    </section>
  );
}
