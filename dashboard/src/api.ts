export type Status =
  "waiting" | "in_progress" | "awaiting_signoff" | "decided" | "needs_handler";
export type DecisionKind = "approve" | "decline" | "refer";
export type TodoStatus = "to_do" | "in_progress" | "done" | "for_handler";

export interface ClaimSummary {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  amount_claimed: number;
  submitted_on: string;
  status: Status;
  decision: DecisionKind | null;
  payout: number | null;
  paid: boolean;
  failures: number;
}

export interface Item {
  description: string;
  category: string;
  goods_types: string[];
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
  calculation: string;
  reason: string;
  policy_section: string;
  decided_at: string;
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
  sections_read: SectionRead[];
  decision: Decision | null;
  payment: { amount: number; paid_at: string } | null;
  sign_off: { handler_id: string; signed_at: string } | null;
}

export interface SectionRead {
  thread_id: string;
  section_id: string;
  document: string;
  title: string;
  read_at: string;
}

export interface Result {
  claim_id: string;
  attempts: number;
  seconds: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  cost_eur: number | null;
  decision_correct: boolean | null;
  payout_correct: boolean | null;
  handler_decision: DecisionKind | null;
  handler_payout: number | null;
}

export interface Accuracy {
  claims: number;
  decisions_right: number;
  decision_accuracy: number | null;
  agent_total: number;
  handler_total: number;
  payout_accuracy: number | null;
  overall_accuracy: number | null;
}

export interface Todo {
  task: string;
  status: TodoStatus;
  claim_id: string | null;
}

export interface Run {
  run_id: string;
  cap: number;
  status: "running" | "finished" | "failed";
  todos: Todo[];
  summary: string;
  started_at: string;
  finished_at: string | null;
}

export interface Plan {
  name: string;
  deductible: number;
  deductible_applies_to: string[];
  trip_cancellation_max: number;
  trip_delay_waiting_hours: number;
  trip_delay_max: number;
  baggage_delay_waiting_hours: number;
  baggage_delay_max: number;
  baggage_max: number;
  per_item_limit: number;
  passport_max: number;
  emergency_medical_max: number;
}

export interface Policy {
  policy_id: string;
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
  plan_details: Plan;
  add_on_details: { add_on: string; name: string; effect: string }[];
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

export interface Customer {
  customer_id: string;
  name: string;
  customer_since: string;
  previous_claims: PreviousClaim[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  can_approve_over_limit: boolean;
}

export interface Step {
  step_id: number;
  thread_id: string;
  kind:
    "tool_call" | "tool_result" | "message" | "error" | "usage" | "detective";
  text: string;
  recorded_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const body = (await response.json()) as { detail?: unknown };
    throw new Error(
      typeof body.detail === "string" ? body.detail : response.statusText,
    );
  }
  return (await response.json()) as T;
}

function post<T>(path: string, body?: object): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
}

export const api = {
  listClaims: () => request<ClaimSummary[]>("/api/claims"),
  listResults: () => request<Result[]>("/api/results"),
  getAccuracy: () => request<Accuracy>("/api/accuracy"),
  getClaim: (id: string) => request<Claim>(`/api/claims/${id}`),
  getPolicy: (id: string) => request<Policy>(`/api/policies/${id}`),
  getCustomer: (id: string) => request<Customer>(`/api/customers/${id}`),
  listSteps: (id: string) => request<Step[]>(`/api/claims/${id}/steps`),
  listHandlers: () => request<Handler[]>("/api/handlers"),
  getInstructions: () =>
    request<{ queue: string; detective: string; claim: string }>(
      "/api/instructions",
    ),
  runAgent: (id: string) =>
    post<{ thread_id: string }>(`/api/claims/${id}/run`),
  signOff: (id: string, handlerId: string) =>
    post<Claim>(`/api/claims/${id}/sign-off`, { handler_id: handlerId }),
  getLatestRun: () => request<Run | null>("/api/runs/latest"),
  runQueue: (cap: number) => post<Run>("/api/runs/queue", { cap }),
  resetData: () => post<{ claims: number }>("/api/reset"),
};
