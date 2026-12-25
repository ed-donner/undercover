import { useState } from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ProcessClaim } from "./ProcessClaim";
import type { Claim, State } from "./types";

const waiting: Claim = {
  claim_id: "CLM-1001",
  customer_name: "Maya",
  state: "waiting",
  thread_id: null,
  run_failed: false,
  decision: null,
  payment: null,
  sign_off: null,
  source: {
    policy_id: "POL-2001",
    customer_id: "CUS-3001",
    claim_type: "trip_delay",
    summary: "Delay",
    amount_claimed: 420,
  },
};
const accepted = {
  claim_id: "CLM-1001",
  thread_id: "new-thread",
  state: "in_progress",
};
const inProgress: Claim = {
  ...waiting,
  state: "in_progress",
  thread_id: "new-thread",
};

function Row({ initial = waiting }: Readonly<{ initial?: Claim }>) {
  const [claim, setClaim] = useState(initial);
  return (
    <section>
      <p>State: {claim.state}</p>
      <ProcessClaim claim={claim} onUpdate={setClaim} />
    </section>
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it.each(["in_progress", "waiting_for_sign_off", "decided"] satisfies State[])(
  "does not offer processing for %s",
  (state) => {
    render(<Row initial={{ ...waiting, state }} />);
    expect(screen.queryByRole("button")).toBeNull();
  },
);

it("posts once without a body, disables pending actions and updates the row on acceptance", async () => {
  const pending: { resolve?: (response: Response) => void } = {};
  const fetcher = vi.fn(
    () =>
      new Promise<Response>((resolve) => {
        pending.resolve = resolve;
      }),
  );
  vi.stubGlobal("fetch", fetcher);
  render(<Row />);
  const button = screen.getByRole<HTMLButtonElement>("button", {
    name: "Process claim CLM-1001",
  });
  fireEvent.click(button);
  fireEvent.click(button);
  expect(button.disabled).toBe(true);
  expect(button.textContent).toBe("Starting…");
  expect(fetcher).toHaveBeenCalledExactlyOnceWith(
    "/api/claims/CLM-1001/process",
    { method: "POST" },
  );
  await act(async () => {
    pending.resolve?.(new Response(JSON.stringify(accepted), { status: 202 }));
    await Promise.resolve();
  });
  expect(await screen.findByText("State: in_progress")).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Process claim CLM-1001" }),
  ).toBeNull();
});

it("refreshes the saved claim after a conflict and does not submit again", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response("{}", { status: 409 }))
    .mockResolvedValueOnce(new Response(JSON.stringify(inProgress)));
  vi.stubGlobal("fetch", fetcher);
  render(<Row />);
  fireEvent.click(
    screen.getByRole("button", { name: "Process claim CLM-1001" }),
  );
  expect(await screen.findByText("State: in_progress")).toBeDefined();
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(fetcher).toHaveBeenLastCalledWith("/api/claims/CLM-1001", undefined);
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows a service error and waits for a successful status check before enabling processing", async () => {
  const pending: { resolve?: (response: Response) => void } = {};
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response("{}", { status: 503 }))
    .mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          pending.resolve = resolve;
        }),
    );
  vi.stubGlobal("fetch", fetcher);
  render(<Row />);
  fireEvent.click(
    screen.getByRole("button", { name: "Process claim CLM-1001" }),
  );
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    "The processing request failed (HTTP 503).",
  );
  expect(screen.getByRole<HTMLButtonElement>("button").disabled).toBe(true);
  await act(async () => {
    pending.resolve?.(new Response(JSON.stringify(waiting)));
    await Promise.resolve();
  });
  await waitFor(() => {
    expect(screen.getByRole<HTMLButtonElement>("button").disabled).toBe(false);
  });
});

it("requires a read-only Check status after an uncertain network result", async () => {
  const fetcher = vi
    .fn()
    .mockRejectedValueOnce(new Error("Response lost"))
    .mockRejectedValueOnce(new Error("Cannot read status"))
    .mockResolvedValueOnce(new Response(JSON.stringify(waiting)));
  vi.stubGlobal("fetch", fetcher);
  render(<Row />);
  fireEvent.click(
    screen.getByRole("button", { name: "Process claim CLM-1001" }),
  );
  const check = await screen.findByRole("button", {
    name: "Check status CLM-1001",
  });
  expect(
    screen.getByText(/Could not confirm whether processing started/),
  ).toBeDefined();
  fireEvent.click(check);
  expect(
    await screen.findByRole("button", { name: "Process claim CLM-1001" }),
  ).toBeDefined();
  expect(fetcher).toHaveBeenCalledTimes(3);
  expect(fetcher).toHaveBeenLastCalledWith("/api/claims/CLM-1001", undefined);
});

it("uses saved state when the acceptance response is malformed", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response("not json", { status: 202 }))
    .mockResolvedValueOnce(new Response(JSON.stringify(inProgress)));
  vi.stubGlobal("fetch", fetcher);
  render(<Row />);
  fireEvent.click(
    screen.getByRole("button", { name: "Process claim CLM-1001" }),
  );
  expect(await screen.findByText("State: in_progress")).toBeDefined();
  expect(fetcher).toHaveBeenCalledTimes(2);
});
