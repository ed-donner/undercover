import { STATE_LABELS } from "./format";
import type { State } from "./types";

export function StateBadge({ state }: Readonly<{ state: State }>) {
  return <span className={`badge badge-${state}`}>{STATE_LABELS[state]}</span>;
}
