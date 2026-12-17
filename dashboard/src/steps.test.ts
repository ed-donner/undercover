import { expect, it } from "vitest";
import type { Step } from "./api";
import { describeStep } from "./steps";

function step(kind: Step["kind"], name: string, content: string): Step {
  return {
    step_id: 1,
    thread_id: "thread-1",
    kind,
    name,
    content,
    created_at: "2026-12-17T22:15:20+00:00",
  };
}

it("describes the start of a run", () => {
  expect(describeStep(step("start", "start_claim", "Started"))).toEqual({
    title: "Started work",
    text: "Thread thread-1",
  });
});

it("describes a tool call with its input", () => {
  expect(
    describeStep(step("tool_call", "get_policy", '{"policy_id":"POL-2001"}')),
  ).toEqual({
    title: "Reading the policy",
    details: '{\n  "policy_id": "POL-2001"\n}',
  });
});

it("keeps a result that isn't JSON as it is", () => {
  expect(
    describeStep(step("tool_result", "get_policy_wording", "# Wording")),
  ).toEqual({ title: "Read the policy wording", details: "# Wording" });
});

it("shows decisions and payments in full, and marks refusals", () => {
  expect(describeStep(step("tool_result", "decide_claim", "Done."))).toEqual({
    title: "Decision recorded",
    text: "Done.",
    refused: false,
  });
  expect(
    describeStep(step("tool_result", "pay_claim", "Refused: needs sign-off")),
  ).toEqual({
    title: "Payment refused",
    text: "Refused: needs sign-off",
    refused: true,
  });
});

it("names an unknown tool plainly", () => {
  expect(describeStep(step("tool_call", "other", "{}")).title).toBe(
    "Calling other",
  );
  expect(describeStep(step("tool_result", "other", "{}")).title).toBe(
    "Result of other",
  );
});

it("shows what the agent says", () => {
  expect(describeStep(step("reply", "agent", "Approved."))).toEqual({
    title: "The agent says",
    text: "Approved.",
  });
});
