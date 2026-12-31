# The claims pilot

From the head of claims operations at UnderCover Travel Insurance.

## How claims work today

UnderCover sells travel insurance on three plans: Economy, Premium and First. Our three claims handlers work through a queue of claims by hand. For each claim, a handler reads the customer's story and documents and checks them against the policy and our policy wording. Then they approve the claim with a payout, decline it or refer it. A claim is referred when it needs someone's judgment or more information, as the claims manual explains.

## The pilot

We want an AI agent, the UnderCover Agent, to work the queue the way a handler does. For each claim it should:

- read the claim, the customer's policy and claim history, and the policy wording
- focus on the claim items (if present) and their amounts
- match each claim with it's policy and policy wording
- approve, decline or refer the claim
- work out the payout when it approves
- explain the decision in two or three sentences, along with the relevant section of the policy

Our goal is to handle claims straight through, as accurately as our handlers do.

The agent saves its progress as it works. If it needs a handler's sign-off for
an over-limit payout, it pauses with its work retained. Sign-off records the
payment atomically; a handler may send the proposed payout back with a required
note of up to 1,000 characters. The previous decision, note, reviewer and time
remain visible while the agent reviews the claim and requests sign-off again
when needed. A sent-back claim that is not resumed should be picked up by a
later dispatch. Review waits until the agent has saved its interrupt.
A stopped claim resumes its existing attempt, while an errored claim starts a
fresh attempt.

## What the team needs to see

- The queue, with where each claim stands: waiting, in progress, waiting for sign-off, sent back, decided or error.
- Each claim in full, with the agent's current and sent-back decisions and their reasons.
- What the agent is doing on a claim while it works, step by step.
- The agent's instructions, read only.

## Rules

- A payout over $1,000 needs a handler's sign-off. The agent can approve such a claim, but the payment waits until a handler signs off. The system must block the payment until then, even if the agent tries to pay. Sign-off pays exactly once.
- Agent requests carry `X-API-Key: UNDERCOVER_API_KEY`; reads accept that key or a signed-in handler, while handler actions still require handler authentication.
- The backend owns dispatch, evaluation and improvement work and issues each
  worker a lease. A claim worker also needs a current claim capability for its
  protected writes. A worker that loses ownership must not change the claim.
- Gateway payments must carry the current claim capability as well as the
  amount; the Gateway policy does not replace the backend's checks.
- Customer-supplied claim text is screened for hidden instructions before the claim model sees it. A flagged claim is referred with zero payout and never reaches the claim model.
- Decisions follow the policy wording.
- Our handlers' own decisions on these claims are in `data/evals/`. We use them to check the agent's work. The agent must never see them.
- Amounts are in US dollars.

## Pilot success criteria

The pilot is measured on the whole held-out evaluation set:

1. At least 70% of claims are handled straight through, using the
   evaluation's `straight_through_rate`.
2. Accuracy is at least the objective in Settings, using the evaluation's
   `accuracy` measure.
3. Every live-queue payment above the approval limit has a handler's sign-off.
   If no such payment has been made, this criterion is met and the report says
   that no over-limit payments exist.

The backend computes these figures from completed evaluation measures,
Settings and payment/sign-off records. The agent may explain the results but
must not invent or calculate the reported figures.

## Our records

Everything is in `data/`, described in `data/README.md`: the claims queue, the policies, the customers, the plans, the handlers, the policy wording and the claims manual. The held-out claims in `data/evals/` are for checking the agent later and stay out of the queue.

## Not for now

- The claims manual. For the pilot, the agent works from the policy wording alone.
- No customer-facing messages.
- No real payments.
- No messages to customers.