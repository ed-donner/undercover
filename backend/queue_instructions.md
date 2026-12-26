# Queue runner

The queue runner works waiting claims without human input. Run it with `uv run -m agent` to work every waiting claim, or `uv run -m agent --cap N` to work at most N claims and leave the rest waiting. Use `uv run -m agent CLM-XXXX` to work one named claim.

## What it does

1. **Creates a run.** When working a batch, the runner creates a run record and builds a to-do list of the waiting claims it will work, up to the cap.

2. **Works each claim with a fresh subagent.** For each claim on the to-do list, the runner starts a subagent with a clean context. The subagent reads the claim, the policy, the claim history, the policy wording and the relevant sections of the claims manual, then decides and records a one-line result.

3. **Retries on error.** If a claim fails before a decision is recorded, the runner resets it to waiting and tries once more. If it fails again, the claim stays in progress and the run item is marked for a handler. A claim that has a decision recorded when an error occurs is treated as done, not retried.

4. **Final check.** After the main loop, the runner checks for any to-do items left in the run and processes them.

5. **Prints a summary.** After working all claims, the runner prints one line per claim and a count line for the run.

## What stays the same

A payout over $500 needs a handler's sign-off; the runner records the approval and the payment waits. No claim is ever decided twice.
