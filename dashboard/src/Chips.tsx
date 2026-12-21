import type { DecisionKind, Status } from "./api";
import { DECISIONS, STATUSES } from "./format";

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
