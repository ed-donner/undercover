# Shantonav's UnderCover pilot extensions

After building the pilot from [PLAN.md](../../docs/PLAN.md), I wanted handlers to start processing from the dashboard. I added a **Process claim** button beside each waiting claim. The backend reserves the claim and runs the existing agent in the background, while dashboard polling shows its activity and decision. Dashboard and CLI starts share duplicate protection, and approvals over $1,000 still require human sign-off before payment. The workflow is described in the [dashboard-trigger addendum](../../docs/PLAN_DASHBOARD_TRIGGER.md).

When a run failed and left a claim **In progress**, I needed a controlled way to try again. I added `uv run -m agent CLM-1001 --retry`, which starts a fresh attempt only after a recorded failure with no decision, preserving earlier activity. The [CLI retry extension](../../docs/PLAN.md#cli-retry-extension--explicit-retry-of-a-failed-claim) explains the safeguards.

To repeat local demonstrations, I also added `uv run -m backend.reset_claims`. With services stopped, it backs up the database, clears processing results and activity, and returns claims to **Waiting** while keeping business records. The [local reset extension](../../docs/PLAN.md#local-claim-reset-extension) covers this terminal command and its dry-run option.

These additions have automated tests, including Playwright journeys using stub models. [STATUS.md](../../docs/STATUS.md) contains operating instructions and limitations, including background runs being interrupted by backend restarts.
