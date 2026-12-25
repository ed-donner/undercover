export type Json =
  string | number | boolean | null | Json[] | { [key: string]: Json };
export type State =
  "waiting" | "in_progress" | "waiting_for_sign_off" | "decided";
export interface Decision {
  thread_id: string;
  outcome: "approve" | "decline" | "refer";
  payout: string;
  calculation: string;
  explanation: string;
  policy_references: number[];
}
export interface Claim {
  claim_id: string;
  source: {
    policy_id: string;
    customer_id: string;
    claim_type: string;
    summary: string;
    amount_claimed: number;
    [key: string]: Json;
  };
  customer_name: string;
  state: State;
  thread_id: string | null;
  run_failed: boolean;
  decision: Decision | null;
  sign_off: {
    handler_id: string;
    timestamp: string;
    decision_id: number;
    amount: string;
  } | null;
  payment: { timestamp: string; amount: string } | null;
}
export interface Activity {
  id: number;
  timestamp: string;
  kind: string;
  summary: string;
  thread_id: string;
}
export interface Handler {
  handler_id: string;
  name: string;
  can_approve_over_limit: boolean;
}
export const stateLabels: Record<State, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
};
export const money = (value: string | number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    Number(value),
  );

export interface ProcessAccepted {
  claim_id: string;
  thread_id: string;
  state: "in_progress";
}
