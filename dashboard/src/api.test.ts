import { afterEach, expect, it, vi } from "vitest";
import { api, ApiError } from "./api";
import { json, stubFetch } from "./testing";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("raises the backend's message", async () => {
  stubFetch({
    "/api/claims/CLM-9": () => json({ detail: "There is no claim CLM-9" }, 404),
  });
  await expect(api.claim("CLM-9")).rejects.toEqual(
    new ApiError(404, "There is no claim CLM-9"),
  );
});

it("falls back to the status text for a detail that is not a message", async () => {
  stubFetch({
    "/api/claims": () =>
      new Response(JSON.stringify({ detail: [{ msg: "bad" }] }), {
        status: 422,
        statusText: "Unprocessable Content",
      }),
  });
  await expect(api.claims()).rejects.toThrow("Unprocessable Content");
});
