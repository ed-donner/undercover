# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, and the policy wording
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy

Our goal is to handle claims straight through, as accurately as our handlers do.

## Working the queue

The dispatcher works every waiting claim and every claim left in progress, oldest submitted first, with up to N claim agents at once. It uses no model to choose work. Each claim runs in its own graph thread and saves progress after every step, so a later dispatch resumes from the saved step without counting a new attempt. A dispatch skips a claim the service is already resuming after sign-off.

A rate limit or timeout retries the same claim attempt from its last saved step. If those retries run out, the claim stays in progress for the next dispatch. Any other failure resets the claim and the dispatch tries it once more; a second failure leaves it for a handler. One failed claim does not stop the dispatch, and the system never decides or pays a claim twice. The app coordinates one dispatch, evaluation or working improvement round at a time in the database, so this limit also holds across app processes. A claim resuming after sign-off or send-back runs independently and the dispatcher skips it while its resume heartbeat is current. Work with no heartbeat for five minutes is marked stopped with the reason `The agent stopped answering` and can be retried.

When an approved payout is over the limit, the agent keeps its decision and waits for a handler. The handler signs off in the dashboard or sends the claim back with a required note of up to 1,000 characters. The backend records the authenticated handler's sign-off and payment together; the agent resumes the same thread and finishes without calling the payment operation again. When sent back, the prior decision and note stay in history, the current decision is cleared, and the agent resumes the same thread with a fresh model-call allowance. Approved payouts at or below the limit are paid by the agent workflow.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off or decided.
- Each claim in full, with the agent's decision and its reasons.
- What the agent is doing on a claim while it works, including tool calls, context lookups, memory activity and refusals.
- The context the agent used, with distinct lookups grouped by source file and each source's owner, system and review date.
- The claim agent's instructions, read only.
- A dispatch's claims and statuses, plus a summary of its decisions, approvals waiting for sign-off, claims needing a handler, model cost and working time.
- A Scoreboard of evaluations with decision accuracy, accuracy within one dollar, mistake cost, straight-through rate, model cost and time; each result opens to the claim comparisons and claim copy.
- An explanation grade and grounds and section checks for each evaluation, with judge cost shown separately from claim-agent cost.
- Version history for the claim-agent configuration, including held-out measures and the change from the prior version.
- A Settings page for the approval limit and improvement objectives, thresholds, spending cap and evaluation concurrency. Show the allowed claim-agent models and their prices.
- An Improvement page where senior handlers can review measured proposals, round progress, held-out results, verdicts, spending and recipe history.

Handlers can start a dispatch from the queue page and choose N from 1 to 25, starting at 3. They can start an evaluation on the Scoreboard for either the evaluation set or the held-out set, using all claims or its five `tiny` claims. The app saves each run, evaluation and improvement round before sending its ID to the AgentCore app. It also records proposal reviews before asking the agent to continue. A request that times out leaves its work open for status checks; a definite refusal stops the app-created record or restores the proposal review.

## Rules

- A payout over the configured approval limit (initially $1,000) needs a senior handler's sign-off. The agent can approve such a claim, but the payment waits until a handler signs off. The payment operation rejects any amount over the configured limit before it looks up a claim. Sign-off records payment in the backend.
- Decisions follow the policy wording and the claims manual. The agent looks up the relevant sections of both while working and shows the distinct context lookups and their sources.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- Amounts are in US dollars.

## Configuration and improvement

The claim agent's instructions, model and reasoning effort are stored as immutable configuration versions. Dispatches and evaluations record the version they use. The Configuration page shows each version's change, approval and held-out scores. Model prices and reasoning-effort choices come from the allowed-model data file.

Evaluations grade decided claims against the handlers' reasons and references. The backend keeps the judge result, including its F-to-A likelihoods, explanation score and grounds and section checks. It grades an undecided claim F without calling the judge and excludes failed or ungraded calls from the average.

A senior handler can start or stop one improvement round at a time and approve or reject each configuration or recipe proposal. The improver can read handler labels and reasons from the evaluation set, but it sees only aggregate measures from held-out evaluations. A candidate changes the current version only after approval and a passing held-out verdict against the configured objectives, noise and tolerance. Each round freezes its settings, accounts for improver, agent and judge costs against its spend limit, and rolls back stopped or unaffordable trials.

Handlers sign in with email and password through Supabase Auth. There is no sign-up. The backend resolves each session to a seeded handler and enforces permissions for sign-off, dispatches, evaluations, settings and improvement actions. Dana Whitfield can approve over-limit payouts; Marcus Oyelaran and Priya Raman cannot. Agent-to-backend requests carry `UNDERCOVER_API_KEY` in `X-API-Key`. Agent-only operations require that key, shared reads accept the key or a signed-in handler, and the key never authorizes handler actions. Before the claim agent sees submitted claim text, a separate structured-output security check screens it. A flagged claim is referred with zero payout, and a failed check stops work before the claim agent runs. Appearance is stored per browser as light, dark or system.

The dashboard can be built into `dashboard/dist` and served with the backend. The backend also runs as an AWS Lambda Function URL app through `backend.lambda_handler.handler`; Lambda does not run the local database-seeding startup hook. Lambda uses the Supabase transaction pooler with one connection per operation and prepared statements disabled. The AgentCore app runs locally on port 8080 or on AgentCore Runtime; the backend calls the local `/invocations` route by default or Runtime when `UNDERCOVER_AGENT_RUNTIME` is configured. No AWS resources are created by the build or package commands.

## Our records

The operational queue, policies, customers, handlers and configuration seed data are in `data/`, described in `data/README.md`. Plans, policy wording, the claims manual and business reference files are in `context/` and served by the read-only context service. Evaluation and held-out labels stay in backend answer-key tables and out of claim operations. Customer memory is separate from claim history and contains only safe claim summaries and decisions; claim history remains authoritative for repeat-claim rules. Evaluations use isolated claim copies that never enter the queue or dispatch work; a held approval is counted as finished and cannot be signed off.

## Not for now

- No real payments.
- No messages to customers.
