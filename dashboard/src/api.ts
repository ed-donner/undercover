export type Status =
  | "waiting"
  | "in_progress"
  | "waiting_for_sign_off"
  | "decided"
  | "left_for_handler";
export type DecisionKind = "approve" | "decline" | "refer";
export type StepKind = "message" | "tool_call" | "tool_result" | "error";
export type DocumentName = "policy_wording" | "claims_manual";
export type TodoStatus = "to_do" | "in_progress" | "done" | "left_for_handler";

export interface ClaimSummary {
  claim_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  submitted_on: string;
  amount_claimed: number;
  status: Status;
  failures: number;
  decision: DecisionKind | null;
  payout: number | null;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Decision {
  decision: DecisionKind;
  payout: number;
  reason: string;
  policy_section: string;
  decided_at: string;
}

export interface SignOff {
  handler_id: string;
  handler_name: string;
  signed_off_at: string;
}

export interface Payment {
  amount: number;
  paid_at: string;
}

export interface Read {
  read_id: number;
  document: DocumentName;
  section: number;
  title: string;
  read_at: string;
}

export interface Claim {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: ClaimDocument[];
  status: Status;
  failures: number;
  decision: Decision | null;
  sign_off: SignOff | null;
  payment: Payment | null;
  reads: Read[];
}

export interface Policy {
  policy_id: string;
  customer_id: string;
  plan: string;
  add_ons: string[];
  purchased_on: string;
  sold_through: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  status: string;
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  incident_date: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface ClaimHistory {
  customer_id: string;
  name: string;
  previous_claims: PreviousClaim[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  email: string;
  can_approve_over_limit: boolean;
}

export interface Todo {
  content: string;
  status: TodoStatus;
}

export interface Run {
  run_id: number;
  max_claims: number;
  todos: Todo[];
  summary: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface Instructions {
  queue: string;
  claim: string;
}

export interface Step {
  step_id: number;
  kind: StepKind;
  text: string;
  created_at: string;
}

const BASE_URL = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, init);
  if (!response.ok) {
    const { detail } = (await response.json()) as { detail: unknown };
    throw new Error(
      typeof detail === "string"
        ? detail
        : `The request failed with ${String(response.status)}.`,
    );
  }
  return (await response.json()) as T;
}

export const listClaims = () => request<ClaimSummary[]>("/claims");
export const getClaim = (id: string) => request<Claim>(`/claims/${id}`);
export const listSteps = (id: string) => request<Step[]>(`/claims/${id}/steps`);
export const getPolicy = (id: string) => request<Policy>(`/policies/${id}`);
export const getClaimHistory = (id: string) =>
  request<ClaimHistory>(`/customers/${id}/history`);
export const listHandlers = () => request<Handler[]>("/handlers");
export const getCurrentRun = () => request<Run | null>("/runs/current");
export const getInstructions = () => request<Instructions>("/instructions");
export const signOffClaim = (id: string, handlerId: string) =>
  request<Claim>(`/claims/${id}/sign-off`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: handlerId }),
  });
