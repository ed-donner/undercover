# Week 2 Day 1: the concise wording, and an exclusion check that didn't help

By Mike Gentile. The notebook is `week2day1_exclusion_check.ipynb`.

I ran four versions of the agent on the 25 harder claims, three runs each, with GPT-6 Luna, reasoning off and the payout tool. Two use the full policy wording and two use the concise one. One of each pair adds a general instruction: before declining under an exclusion, state the exact limit or date and the matching fact, and decline only if the fact meets the exclusion.

## Results

| Version | Right, each run | Right in all | Decision accuracy | Cost of mistakes, a run |
|---|---|---|---|---|
| Full wording | 20, 21, 21 | 62 of 75 | 0.89 | $2,709 |
| Concise wording | 19, 22, 21 | 62 of 75 | 0.93 | $2,889 |
| Full wording + check | 21, 21, 20 | 62 of 75 | 0.91 | $3,642 |
| Concise wording + check | 18, 21, 22 | 61 of 75 | 0.93 | $2,541 |

Each run cost about 1 cent. No version wrongly paid a claim.

## What I found

- **The wordings came out level.** The concise one got more decisions right and more payouts wrong. Runs of the same version differ by up to 4 claims, so I can't pick a winner from this.
- **Changing `WRONGFUL_DECLINE` didn't change the choice between them.** Both made 5 wrongful declines in three runs, so the full wording stays about $180 a run cheaper at $100, $500, $1,500 and $5,000. That gap is small beside the variation between runs.
- **The check didn't help.** Wrongful declines went from 5 to 5 with the full wording, and from 5 to 4 with the concise one.
- **The agent often contradicts itself.** By my reading, in 10 of the 19 wrongful declines the rationale concludes that the exclusion doesn't apply or that the claim shouldn't be declined, and the agent records a decline anyway. 8 of the 10 are in the two full-wording versions. For CLM-1209 one rationale ends "this should be approved rather than declined".

I expected these to be reading mistakes, which an instruction might fix. Many aren't: the agent reads the rule correctly and records the wrong decision. The decision can't be changed once it's recorded, so it has no chance to correct itself.

## What I'd try next

Have the code check that the rationale and the decision agree before it accepts a decline, and turn on low reasoning to see if the contradictions go away.

## Caveats

Three runs of 25 claims is still a small sample. I wrote the check after seeing these claims, so a version that worked would need testing on new ones. The count of contradictions is a judgment from reading the rationales, which the notebook prints.
