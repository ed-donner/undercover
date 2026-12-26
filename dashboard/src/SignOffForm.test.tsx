import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SignOffForm } from "./SignOffForm";
import { HANDLERS, stubApi, WAITING_CLAIM } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("signs off as the chosen handler", async () => {
  const fetchMock = stubApi({
    "/api/handlers": HANDLERS,
    "POST /api/claims/CLM-1008/sign-off": {
      ...WAITING_CLAIM,
      state: "decided",
    },
  });
  const onSignedOff = vi.fn();
  render(<SignOffForm claimId="CLM-1008" onSignedOff={onSignedOff} />);
  const button = screen.getByRole("button", { name: "Sign off and pay" });
  expect(button.hasAttribute("disabled")).toBe(true);

  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.change(screen.getByLabelText("Signed off by"), {
    target: { value: "HND-01" },
  });
  fireEvent.click(button);
  await waitFor(() => {
    expect(onSignedOff).toHaveBeenCalled();
  });
  expect(fetchMock).toHaveBeenCalledWith("/api/claims/CLM-1008/sign-off", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: "HND-01" }),
  });
});

it("says when the sign-off is refused", async () => {
  stubApi({ "/api/handlers": HANDLERS });
  render(<SignOffForm claimId="CLM-1008" onSignedOff={vi.fn()} />);
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(screen.getByLabelText("Signed off by"), {
    target: { value: "HND-02" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off and pay" }));
  expect(await screen.findByRole("alert")).toBeDefined();
});
