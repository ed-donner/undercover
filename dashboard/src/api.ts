export type Status =
  "waiting" | "in_progress" | "waiting_for_sign_off" | "decided";
export type Outcome = "approve" | "decline" | "refer";

export interface ClaimSummary {
  claim_id: string;
  summary: string;
  amount_claimed_cents: number;
  status: Status;
  outcome: Outcome | null;
}

export interface Decision {
  outcome: Outcome;
  payout_cents: number;
  reason: string;
  policy_section: number;
  policy_title: string;
  policy_wording_version: string;
  decided_at: string;
}

export interface SignOff {
  handler_id: string;
  handler_name: string;
  signed_at: string;
}

export interface Payment {
  amount_cents: number;
  paid_at: string;
}

export interface Handler {
  handler_id: string;
  name: string;
  can_approve_over_limit: boolean;
}

export type EventType =
  | "started"
  | "claim_read"
  | "policy_wording_read"
  | "decided"
  | "failed"
  | "signed_off"
  | "paid";

interface Activity {
  event_id: number;
  thread_id: string | null;
  event_type: EventType;
  occurred_at: string;
}

interface ClaimItem {
  description: string;
  category: string;
  amount_cents: number;
}

interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

interface Policy {
  policy_id: string;
  purchased_on: string;
  status: string;
  sold_through: string;
  travelers: string[];
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost_cents: number;
  };
}

interface PriorClaim {
  claim_id: string;
  claim_type: string;
  filed_on: string;
  incident_date: string;
  outcome: string;
  summary: string;
  amount_paid_cents: number;
}

interface Customer {
  customer_id: string;
  name: string;
  email: string;
  phone: string;
  date_of_birth: string;
  customer_since: string;
  address: { street: string; city: string; state: string; zip: string };
  previous_claims: PriorClaim[];
}

export interface ClaimDetail extends ClaimSummary {
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  story: string;
  items: ClaimItem[];
  documents: ClaimDocument[];
  customer: Customer;
  policy: Policy;
  plan: { name: string };
  add_ons: { add_on: string; name: string; effect: string }[];
  decision: Decision | null;
  sign_off: SignOff | null;
  payment: Payment | null;
  activity: Activity[];
}

async function request<T>(path: string, options: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    if (
      body &&
      typeof body === "object" &&
      "detail" in body &&
      typeof body.detail === "string"
    ) {
      throw new Error(body.detail);
    }
    throw new Error(`The backend returned ${String(response.status)}.`);
  }
  return (await response.json()) as T;
}

export function loadQueue(signal: AbortSignal): Promise<ClaimSummary[]> {
  return request("/api/claims", { signal });
}

export function loadClaim(
  id: string,
  signal: AbortSignal,
): Promise<ClaimDetail> {
  return request(`/api/claims/${encodeURIComponent(id)}`, { signal });
}

export function loadInstructions(
  signal: AbortSignal,
): Promise<{ text: string }> {
  return request("/api/agent-instructions", { signal });
}

export function loadHandlers(signal: AbortSignal): Promise<Handler[]> {
  return request("/api/handlers", { signal });
}

function submit<T>(
  id: string,
  operation: string,
  body: Record<string, string | number>,
) {
  return request<T>(`/api/claims/${encodeURIComponent(id)}/${operation}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function signOff(id: string, handlerId: string) {
  return submit<{ sign_off: SignOff }>(id, "sign-off", {
    handler_id: handlerId,
  });
}

export function pay(id: string, amountCents: number) {
  return submit<Payment>(id, "payment", { amount_cents: amountCents });
}
