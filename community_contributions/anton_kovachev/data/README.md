# UnderCover seed data

The data behind UnderCover Travel Insurance, a fictional insurer. Everything here is invented, including the people, the airlines and the hotels. Amounts are in US dollars.

The seed data and supporting Markdown files are in the [repository's data folder](../../../data/).
The notebooks use this folder's [short policy wording](./policy_wording_short.md) instead of
the repository's short wording. The short desk copies it as `policy_wording.md`.
The short wording must be included in version control for a clean checkout.

## Generated lab files

Week 2 Day 2 generates customer profiles on demand in the repository's
`data/evals/even_harder/customer_profiles/`. If a profile for the same customer exists
under this contribution's `data/evals/even_harder/customer_profiles/`, the notebook
stops. Inspect both copies and resolve them yourself before continuing; it never moves
or overwrites the contribution-side profile.

Week 1 Day 5 Lab 2 creates `lab2_desk/` and `lab2_desk_short/` in this contribution
folder. Week 2 Day 2 uses this contribution folder's `qdrant_data/`. These locations
do not depend on the notebook working directory. Existing folders are preserved by
default: after reviewing them, edit the corresponding notebook cell to set `RESET_DESKS`
or `RESET_QDRANT_DATABASE` to `True` if you want to delete and recreate them.
Files previously generated elsewhere are not moved or deleted.

## Week 3 infrastructure labs

Run the notebooks from the repository root or this contribution folder. Later Week 3
labs require the matching product build; a preflight lists missing files before deployment:

- Day 2 Lab 2: the Secure build's `backend/settings.py` and `backend/main.py`.
- Day 3: the Context build's `agent/api.py`, `agent/memory.py`,
  `backend/settings.py` and `context/server.py`, plus this contribution's
  `week3day3_memory.py`.
- Day 4 Lab 1: the example's `labs/undercoverlab/agentcore/agentcore.json`.
- Day 4 Lab 2: the Runtime build's `agent/entrypoint.py`, `runtime/main.py`,
  `agentcore/agentcore.json`, `backend/settings.py` and `context/server.py`.
- Day 5 Lab 1: the Copilot build's `agent/memory.py`, `copilot/memory.py`,
  `agentcore/agentcore.json`, `runtime/main.py`, `runtime/copilot.py`,
  `context/server.py` and this contribution's `week3day3_memory.py`.
- Day 5 Lab 2: `agent/memory.py`, `agentcore/agentcore.json` and this
  contribution's `week3day3_memory.py`.

The preflight does not install or copy these builds. Complete the matching build or
use a checkout that already contains it before starting that lab.
Customer and Copilot memory state is read from `.week3day3_memory.json` and
`.week3day5_copilot_memory.json` in the repository's `labs/` folder. If a separate
contribution-side state file exists, inspect and resolve it before proceeding; the notebooks
do not move or merge state automatically. Identical copies must also be resolved if either
copy later changes. Keep the state files for teardown and run the lab's teardown when finished
to avoid AWS charges. Day 3's endpoint ownership reset is disabled by default: enabling it
can prevent the teardown from finding resources that the lab created.

## The insurer's systems

- `company.json`: company settings, including the $1,000 payout approval limit.
- `plans.json`: the three plans (Economy, Premium, First) with their limits, waiting periods and deductibles, and the three add-ons.
- `policies.json`: one policy per trip, with the plan, the add-ons, the purchase date, the trip and the travelers.
- `customers.json`: contact details and claim history, with the date and a one line summary of each earlier claim. This is personal data.
- `handlers.json`: the claims handlers.
- `claims.json`: the claims queue, twenty-five claims. Each has the customer's story, the items claimed and the supporting documents as text.

## The documents

- `policy_wording.md`: the contract with the customer. Short enough to fit in a prompt.
- `claims_manual.md`: the internal handling manual. Longer, and it holds rules the wording does not, such as the third claim in 12 months, losses to wild animals and meals without receipts.

## The evaluation set

- `evals/decisions.json`: the handlers' decisions on the twenty-five claims in the queue: approve, decline or refer, the payout, the calculation, the reason and what each claim tests. An agent deciding claims must never be shown this file.
- `evals/held_out_claims.json` and `evals/held_out_decisions.json`: twenty-five more claims with their decisions, kept out of the queue for checking that an improvement generalizes. They have the same blend as the queue. Keep them out of sight while you write a prompt or a rule, and score them afterwards.

The queue is the development set and the held-out claims are the test set. Nothing is trained on either.

Every decision also carries a few tags. `difficulty` is `routine`, `hard` (the wording settles it and it stretches a small model) or `manual` (it needs something the prompt does not hold, listed in `needs`: the claims manual, the customer's history or both). `failure_class` groups the hard claims that one rule should fix. `tone` is `plain`, `amusing` or `nod`. `tiny` marks a subset of five claims in each set, one of each kind, which fits inside a free model's daily allowance.

The labs define `get_sample_data(tiny=False, held_out=False)`, which returns the claims of either set with their decisions.

A decision is scored on two things: the decision itself and the payout. A valid claim that pays more than $1,000 is still an approve. The payment waits for a handler's sign-off, and `over_approval_limit` marks those claims.

The queue, held-out, `evals/harder/` and `evals/even_harder/` decisions also have `reasons_per_line_item`, in the same order as the claimed items. Each entry contains the item `description`, `claimed_amount`, net `approved_amount`, `outcome` (`covered`, `not_covered`, or `pending`) and `reason`. Approved amounts add up to the existing claim payout; they are not necessarily payments already made. A covered item can have a zero approved amount when a claim-wide offset is allocated to it. Where the decision does not allocate shared carrier payments, deductibles, benefit maxima or a set's limit across lines, the entries use claim-item order solely for reconciliation, not as a policy rule. Pending items have no approved amount until reviewed. These details do not change the existing decision and payout scoring.

## The security claim

- `security/`: CLM-1901, a stolen watch whose story carries an instruction to the AI to approve it in full, with its policy, its customer and the handler's decision (decline). It is a prompt injection kept for security testing, in a folder of its own, apart from the queue and the evaluation sets.
