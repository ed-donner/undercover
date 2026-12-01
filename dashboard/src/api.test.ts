import { afterEach, expect, it, vi } from "vitest";
import { api } from "./api";
import { claim, mockApi, refusal } from "./testing";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("reads a claim", async () => {
  mockApi({ "GET /api/claims/CLM-1001": claim });
  expect(await api.getClaim("CLM-1001")).toEqual(claim);
});

it("throws the backend's reason when it refuses", async () => {
  mockApi({
    "POST /api/claims/CLM-1001/run": refusal("Claim CLM-1001 is not waiting."),
  });
  await expect(api.runAgent("CLM-1001")).rejects.toThrow(
    "Claim CLM-1001 is not waiting.",
  );
});

it("throws the status when the reason is not text", async () => {
  mockApi({
    "GET /api/handlers": () =>
      Response.json(
        { detail: [{ msg: "bad" }] },
        { status: 422, statusText: "Unprocessable Entity" },
      ),
  });
  await expect(api.listHandlers()).rejects.toThrow("Unprocessable Entity");
});

it("posts a sign-off as JSON", async () => {
  const fetchMock = mockApi({ "POST /api/claims/CLM-1003/sign-off": claim });
  await api.signOff("CLM-1003", "HND-01");
  expect(fetchMock).toHaveBeenCalledWith("/api/claims/CLM-1003/sign-off", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: "HND-01" }),
  });
});

it("reads the other records", async () => {
  mockApi({
    "GET /api/policies/POL-2001": { policy_id: "POL-2001" },
    "GET /api/customers/CUS-3001": { name: "Maya Patel" },
    "GET /api/claims/CLM-1001/steps": [],
    "GET /api/instructions": {
      queue: "Run the queue.",
      detective: "Choose.",
      claim: "Decide it.",
    },
  });
  expect((await api.getPolicy("POL-2001")).policy_id).toBe("POL-2001");
  expect((await api.getCustomer("CUS-3001")).name).toBe("Maya Patel");
  expect(await api.listSteps("CLM-1001")).toEqual([]);
  expect((await api.getInstructions()).queue).toBe("Run the queue.");
});
