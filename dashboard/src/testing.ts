import { vi } from "vitest";
import type { QueueItem } from "./api";

function respond(body: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(body), { status }));
}

/**
 * Stub fetch with a canned reply for each GET path, and a function for each
 * POST path that takes the request body. Any other path is a 404.
 */
export function stubApi(
  gets: Record<string, unknown>,
  posts: Record<string, (body: unknown) => unknown> = {},
) {
  const fetch = vi.fn((path: string, init?: RequestInit) => {
    if (init?.method === "POST" && path in posts) {
      return respond(posts[path](JSON.parse(init.body as string)));
    }
    if (path in gets) return respond(gets[path]);
    return respond({ detail: `${path} not found` }, 404);
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

export function queueItem(overrides: Partial<QueueItem>): QueueItem {
  return {
    claim_id: "CLM-1001",
    claimant: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled",
    submitted_on: "2026-06-24",
    amount_claimed: 420,
    status: "waiting",
    decision: null,
    payout: null,
    ...overrides,
  };
}
