import type { Step } from "./api";

export interface StepView {
  title: string;
  /** Short text shown in full under the title. */
  text?: string;
  /** Longer content, shown when the step is expanded. */
  details?: string;
  refused?: boolean;
}

const CALLS: Partial<Record<string, string>> = {
  get_claim: "Reading the claim",
  get_policy: "Reading the policy",
  get_claim_history: "Reading the claim history",
  get_policy_wording: "Reading the policy wording",
  decide_claim: "Recording the decision",
  pay_claim: "Paying the claim",
};

const RESULTS: Partial<Record<string, string>> = {
  get_claim: "Read the claim",
  get_policy: "Read the policy",
  get_claim_history: "Read the claim history",
  get_policy_wording: "Read the policy wording",
  decide_claim: "Decision recorded",
  pay_claim: "Payment",
};

function pretty(json: string): string {
  try {
    return JSON.stringify(JSON.parse(json), null, 2);
  } catch {
    return json;
  }
}

export function describeStep(step: Step): StepView {
  switch (step.kind) {
    case "start":
      return { title: "Started work", text: `Thread ${step.thread_id}` };
    case "reply":
      return { title: "The agent says", text: step.content };
    case "tool_call":
      return {
        title: CALLS[step.name] ?? `Calling ${step.name}`,
        details: pretty(step.content),
      };
    case "tool_result":
      if (step.name === "decide_claim" || step.name === "pay_claim") {
        const refused = step.content.startsWith("Refused");
        return {
          title: refused
            ? `${RESULTS[step.name] ?? step.name} refused`
            : (RESULTS[step.name] ?? step.name),
          text: step.content,
          refused,
        };
      }
      return {
        title: RESULTS[step.name] ?? `Result of ${step.name}`,
        details: pretty(step.content),
      };
  }
}
