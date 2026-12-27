import type { DecisionKind, Status, TodoStatus } from "./api";
import { DECISIONS, STATUSES, TODO_STATUSES } from "./format";

export function StatusChip({ status }: Readonly<{ status: Status }>) {
  return <span className={`chip status-${status}`}>{STATUSES[status]}</span>;
}

export function DecisionChip({
  decision,
}: Readonly<{ decision: DecisionKind }>) {
  return (
    <span className={`chip decision-${decision}`}>{DECISIONS[decision]}</span>
  );
}

export function TodoChip({ status }: Readonly<{ status: TodoStatus }>) {
  return <span className={`chip todo-${status}`}>{TODO_STATUSES[status]}</span>;
}
