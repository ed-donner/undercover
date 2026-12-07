import type { ClaimState } from "./api";
import { STATE_LABELS } from "./format";

export function StatePill({ state }: Readonly<{ state: ClaimState }>) {
  return <span className={`pill pill-${state}`}>{STATE_LABELS[state]}</span>;
}
