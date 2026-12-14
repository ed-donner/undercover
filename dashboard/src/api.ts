export type ClaimStatus =
  | "waiting"
  | "in_progress"
  | "waiting_for_sign_off"
  | "decided"
  | "left_for_handler";

export type DecisionType = "approve" | "decline" | "refer";
export type TodoStatus = "to_do" | "in_progress" | "done" | "left_for_handler";

export interface ClaimSummary {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  amount_claimed: number;
  status: ClaimStatus;
  attempts: number;
  failure_reason: string | null;
  decision: DecisionType | null;
  payout: number | null;
  sign_off_required: boolean;
  signed_off: boolean;
  paid: boolean;
}

export interface ClaimItem {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface ClaimStep {
  id: number;
  claim_id: string;
  step_type: string;
  summary: string;
  detail: string;
  created_at: string;
}

export interface PolicyPlan {
  plan: string;
  name: string;
  trip_cancellation_max: number;
  trip_delay_waiting_hours: number;
  trip_delay_max: number;
  baggage_delay_waiting_hours: number;
  baggage_delay_max: number;
  baggage_max: number;
  per_item_limit: number;
  passport_max: number;
  emergency_medical_max: number;
  deductible: number;
}

export interface PolicyRecord {
  policy_id: string;
  customer_id: string;
  plan: string;
  plan_details: PolicyPlan;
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

export interface CustomerRecord {
  customer_id: string;
  name: string;
  email: string;
  phone: string;
  date_of_birth: string;
  address: {
    street: string;
    city: string;
    state: string;
    zip: string;
  };
  customer_since: string;
  previous_claims: PreviousClaim[];
}

export interface ClaimDetail extends ClaimSummary {
  story: string;
  items: ClaimItem[];
  documents: ClaimDocument[];
  rationale: string | null;
  policy_section: string | null;
  signed_off_by: string | null;
  signed_off_at: string | null;
  paid_amount: number | null;
  paid_at: string | null;
  decided_at: string | null;
  policy: PolicyRecord;
  customer: CustomerRecord;
  steps: ClaimStep[];
}

export interface HandlerRecord {
  handler_id: string;
  name: string;
  role: string;
  email: string;
  can_approve_over_limit: boolean;
}

export interface AgentInstructions {
  queue_instructions: string;
  claim_instructions: string;
  model: string;
  payout_approval_limit: number;
}

export interface PolicyWording {
  version: string;
  content: string;
}

export interface RunTodoItem {
  id: number;
  run_id: string;
  position: number;
  claim_id: string;
  title: string;
  status: TodoStatus;
  note: string;
}

export interface AgentRun {
  run_id: string;
  cap: number;
  target_claim_id: string;
  status: string;
  summary: string | null;
  started_at: string;
  finished_at: string | null;
  todos: RunTodoItem[];
}

interface CurrentRunResponse {
  run: AgentRun | null;
}

const STATUS_LABELS: Record<ClaimStatus, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
  left_for_handler: "Left for handler",
};

const TODO_LABELS: Record<TodoStatus, string> = {
  to_do: "To do",
  in_progress: "In progress",
  done: "Done",
  left_for_handler: "Left for handler",
};

export function formatUsd(amount: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}

export function statusLabel(status: ClaimStatus): string {
  return STATUS_LABELS[status];
}

export function todoStatusLabel(status: TodoStatus): string {
  return TODO_LABELS[status];
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    throw new Error(`Request failed (${String(response.status)})`);
  }
  return (await response.json()) as T;
}

export function checkHealth(): Promise<boolean> {
  return fetch("/api/health")
    .then((response) => response.ok)
    .catch(() => false);
}

export function fetchClaims(): Promise<ClaimSummary[]> {
  return fetchJson<ClaimSummary[]>("/api/claims");
}

export function fetchClaim(claimId: string): Promise<ClaimDetail> {
  return fetchJson<ClaimDetail>(`/api/claims/${claimId}`);
}

export function fetchHandlers(): Promise<HandlerRecord[]> {
  return fetchJson<HandlerRecord[]>("/api/handlers");
}

export function fetchAgentInstructions(): Promise<AgentInstructions> {
  return fetchJson<AgentInstructions>("/api/agent/instructions");
}

export function fetchPolicyWording(): Promise<PolicyWording> {
  return fetchJson<PolicyWording>("/api/policy-wording");
}

export async function fetchCurrentRun(): Promise<AgentRun | null> {
  const data = await fetchJson<CurrentRunResponse>("/api/runs/current");
  return data.run;
}

export async function signOffAndPay(
  claimId: string,
  handlerId: string,
  amount: number,
): Promise<ClaimDetail> {
  await fetchJson<ClaimDetail>(`/api/claims/${claimId}/sign-off`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: handlerId }),
  });
  return fetchJson<ClaimDetail>(`/api/claims/${claimId}/pay`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount }),
  });
}
