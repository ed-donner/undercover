export function configurationResponse() {
  return {
    current_version: 2,
    versions: [
      {
        version: 1,
        instructions: "Read the policy and compare the claim evidence.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
        reason: "Initial production configuration.",
        proposed_by: "System",
        approved_by: "System",
        held_out_scores: [{ accuracy: 0.8, grade: 1.8 }],
        diff: "--- configuration-v0\n+++ configuration-v1\n+Read the policy and compare the claim evidence.",
      },
      {
        version: 2,
        instructions:
          "Read the policy wording. Compare evidence before choosing an outcome.",
        model: "openai/gpt-6-luna",
        reasoning_effort: "low",
        reason: "Clarify the evidence review.",
        proposed_by: "Dana Whitfield",
        approved_by: "Dana Whitfield",
        held_out_scores: [{ accuracy: 0.84, grade: 2.1 }],
        diff: "@@\n-Read the policy and compare the claim evidence.\n+Read the policy wording. Compare evidence before choosing an outcome.",
      },
    ],
  };
}

export function evaluationResponse() {
  return {
    run_id: "run-visual-01",
    status: "complete",
    concurrency: 25,
    dataset: "queue",
    size: "whole",
    model: "openai/gpt-6-luna",
    reasoning_effort: "low",
    metrics: {
      decision_accuracy: 0.84,
      accuracy: 0.8,
      cost_of_mistakes: 35.2,
      grade: 2.1,
      judge_cost: 0.025,
      straight_through: 0.6,
      model_cost_per_claim: 0.015,
      time_per_claim: 8.2,
      run_seconds: 205,
    },
    claims: [
      {
        claim: { claim_id: "CLM-1001", status: "decided" },
        agent: {
          decision: "approve",
          payout: 245,
          reason: "Policy section 3 applies.",
        },
        handler: {
          decision: "approve",
          payout: 245,
          reason: "Evidence supports the claim.",
        },
        decision_accuracy: true,
        accuracy: true,
        mistake_cost: 0,
        grade: 2.1,
        letter: "B",
        same_grounds: 0.8,
        same_section: 0.9,
      },
    ],
  };
}
