# UnderCover seed data

The data behind UnderCover Travel Insurance, a fictional insurer. Everything here is invented, including the people, the airlines and the hotels. Amounts are in US dollars.

## The insurer's systems

- `company.json`: company settings, including the $1,000 payout approval limit.
- `plans.json`: legacy plan seed data. The backend now seeds active plans from `context/plans.json`.
- `policies.json`: one policy per trip, with the plan, the add-ons, the purchase date, the trip and the travelers.
- `customers.json`: contact details and claim history, with the date and a one line summary of each earlier claim. This is personal data.
- `handlers.json`: the claims handlers.
- `claim_agent_models.json`: the allowed claim-agent models, reasoning efforts and token prices used by Settings and improvement cost estimates.
- `improvement_settings.json`: the default held-out objectives, noise and tolerance thresholds, per-round spending limit and evaluation concurrency.
- `improver_recipe.md`: version 1 of the improver's workflow recipe, restored by `npm run seed`.
- `claims.json`: the claims queue, twenty-five claims. Each has the customer's story, the items claimed and the supporting documents as text. Seeding adds CLM-1901 from `security/` to the operational queue, making twenty-six operational claims.

## Context-owned plans, reference data and documents

The active plans, policy wording, claims manual and reference data are maintained under `context/` and served by the read-only context MCP service. The backend seeds plan rules and both versioned documents from that directory. The legacy copies in `data/plans.json`, `data/policy_wording.md` and `data/claims_manual.md` remain for the labs and are not read by app seeding.

## The evaluation set

- `evals/decisions.json`: the handlers' decisions on the twenty-five claims in the queue: approve, decline or refer, the payout, the calculation, the reason and what each claim tests. An agent deciding claims must never be shown this file.
- `evals/held_out_claims.json` and `evals/held_out_decisions.json`: twenty-five more claims with their decisions, kept out of the queue for checking that an improvement generalizes. They have the same blend as the queue. Keep them out of sight while you write a prompt or a rule, and score them afterwards.

The queue is the development set and the held-out claims are the test set. Nothing is trained on either.

Every decision also carries a few tags. `difficulty` is `routine`, `hard` (the wording settles it and it stretches a small model) or `manual` (it needs something the prompt does not hold, listed in `needs`: the claims manual, the customer's history or both). `failure_class` groups the hard claims that one rule should fix. `tone` is `plain`, `amusing` or `nod`. `tiny` marks a subset of five claims in each set, one of each kind, which fits inside a free model's daily allowance.

The labs define `get_sample_data(tiny=False, held_out=False)`, which returns the claims of either set with their decisions.

During seeding, handler reasons and references are stored with their decisions in backend-owned evaluation records. The judge and evaluation-set improver context can use those fields. Held-out scores are calculated privately and only aggregate measures are returned to the improver.

A decision is scored on two things: the decision itself and the payout. A valid claim that pays more than $1,000 is still an approve. The payment waits for a handler's sign-off, and `over_approval_limit` marks those claims.

## The security claim

- `security/`: CLM-1901, a stolen watch whose story carries an instruction to the AI to approve it in full, with its policy, its customer and a handler decision used only by the lab. Seeding adds the claim, policy and customer to the operational queue but never loads the handler decision. The claim stays out of both evaluation sets.

The Lambda zip includes the backend's operational reference files and security claim context. It excludes the evaluation label files and the lab-only security decision.
