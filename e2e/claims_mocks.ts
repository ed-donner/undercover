import type { Page, Route } from "@playwright/test";

export interface E2EClaim {
  claim_id: string;
  summary: string;
  status: string;
  amount_claimed: number;
  story: string;
  items: { description: string; amount: number }[];
  documents: { name: string; content: string }[];
  activity: {
    kind: string;
    name: string;
    message: string;
    details: Record<string, unknown>;
    sources: {
      file: string;
      system: string;
      owner: string;
      reviewed: string;
    }[];
  }[];
  evidence_read: string[];
  decision: {
    decision: string;
    payout: number;
    reason: string;
    section?: string;
    decided_by?: string;
    decided_at?: string;
    manual_version?: string;
    calculation?: { step: string; amount: number }[];
  } | null;
  signed_off: boolean;
  signed_off_by: string | null;
  signed_off_at: string | null;
  sent_back_decisions?: {
    decision: {
      decision: string;
      payout: number;
      reason: string;
      section?: string;
    };
    note: string;
    sent_back_by: string;
    sent_back_at: string;
  }[];
  paid_by: string | null;
  paid_at: string | null;
  paid_amount: number | null;
  policy: {
    plan: string;
    purchased_on: string;
    add_ons: string[];
    travelers: string[];
    trip: {
      destination: string;
      departs_on: string;
      returns_on: string;
      trip_cost: number;
    };
  };
  customer: {
    name: string;
    previous_claims: {
      claim_id: string;
      filed_on: string;
      summary: string;
      outcome: string;
      amount_paid: number;
    }[];
  };
}

async function sendBackMock(route: Route, claim: E2EClaim): Promise<void> {
  const decision = claim.decision;
  if (!decision)
    throw new Error("The claim needs a decision before send-back.");
  const { note } = route.request().postDataJSON() as { note: string };
  claim.sent_back_decisions ??= [];
  claim.sent_back_decisions.push({
    decision: { ...decision },
    note,
    sent_back_by: "Dana Whitfield",
    sent_back_at: new Date().toISOString(),
  });
  claim.activity.push({
    kind: "status",
    name: "Dana Whitfield",
    message: "Decision sent back for another review.",
    details: { note },
    sources: [],
  });
  claim.status = "waiting_for_signoff";
  claim.decision = {
    ...decision,
    reason:
      "Section 3 covers the delay. The receipt supports the amount after review.",
  };
  await route.fulfill({ json: claim });
}

export async function installClaimMockRoutes(
  page: Page,
  claim: E2EClaim,
): Promise<void> {
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (url.pathname === "/api/auth/me")
      return route.fulfill({
        json: {
          handler_id: "HND-01",
          name: "Dana Whitfield",
          can_approve_over_limit: true,
        },
      });
    if (url.pathname === "/api/claims" && method === "GET")
      return route.fulfill({ json: [claim] });
    if (url.pathname === "/api/instructions")
      return route.fulfill({
        json: {
          claim_instructions:
            "Follow policy wording and manual. Never pay claims.",
        },
      });
    if (url.pathname === "/api/runs/current")
      return route.fulfill({
        json: {
          run_id: "run-test",
          status: "in_progress",
          summary: "CLM-1001: approve $1,200.00",
          items: [
            {
              claim_id: "CLM-1001",
              description: "Review claim",
              status: "done",
            },
          ],
        },
      });
    if (url.pathname.endsWith("/work")) {
      claim.status = "waiting_for_signoff";
      claim.activity.push(
        {
          kind: "lookup",
          name: "read_section",
          message: "Claims manual section 6.",
          details: { document: "claims_manual", number: 6 },
          sources: [
            {
              file: "claims_manual.md",
              system: "Claims operations",
              owner: "Claims Operations",
              reviewed: "2026-08-01",
            },
          ],
        },
        {
          kind: "tool_call",
          name: "record_decision",
          message: "Called record_decision.",
          details: {},
          sources: [],
        },
        {
          kind: "decision",
          name: "UnderCover Agent",
          message: "Decision recorded: approve.",
          details: {},
          sources: [],
        },
      );
      claim.decision = {
        decision: "approve",
        payout: 1200,
        reason: "Section 3 covers this delay. The receipt supports $1,200.",
        section: "Policy wording section 3",
        decided_by: "UnderCover Agent, configuration v1",
        decided_at: "2026-08-28T10:00:00+00:00",
        manual_version: "2026.2",
        calculation: [
          { step: "Hotel and meals", amount: 1350 },
          { step: "Less the deductible", amount: -150 },
        ],
      };
      return route.fulfill({ json: { status: "queued" } });
    }
    if (url.pathname.endsWith("/signoff")) {
      claim.status = "decided";
      claim.signed_off = true;
      claim.signed_off_by = "Claims handler";
      claim.paid_amount = 1200;
      claim.paid_by = "Claims handler";
      claim.paid_at = new Date().toISOString();
      return route.fulfill({ json: claim });
    }
    if (url.pathname.endsWith("/send-back")) return sendBackMock(route, claim);
    if (url.pathname === "/api/claims/CLM-1001")
      return route.fulfill({ json: claim });
    return route.fulfill({ status: 404, json: { detail: "Not found" } });
  });
}
