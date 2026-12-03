import { vi } from "vitest";
import type { ClaimSummary } from "./api";

export const queue: ClaimSummary[] = Array.from({ length: 25 }, (_, index) => ({
  claim_id: `CLM-${String(1001 + index)}`,
  claim_type: "trip_delay",
  summary: `Claim number ${String(index + 1)}`,
  amount_claimed: 420,
  status: "waiting",
  decision: null,
  payout: null,
}));

export function stubApi(routes: Record<string, unknown>) {
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    const key = init?.method === "POST" ? `POST ${path}` : path;
    if (!(key in routes)) {
      return Promise.resolve(new Response("{}", { status: 404 }));
    }
    return Promise.resolve(new Response(JSON.stringify(routes[key])));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
