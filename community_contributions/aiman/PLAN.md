# Plan: the pilot, second round

The first round of the pilot is built (see `docs/STATUS.md`; its plan is in git history). This plan covers what has changed since: the new `docs/BRAND.md`, shadcn/ui in `docs/TECH_STACK.md`, and "Next: comparing models" in `docs/SPEC.md`.

## How it fits together

```
dashboard (React, shadcn/ui) --+
                               +--> backend (FastAPI) --> SQLite
agent (CLI) -------------------+                            ^
scoring command (reads data/evals/) ------------------------+
```

The claim states and the sign-off rule stay as they are.

## Design decisions

**Run history is its own table, and no reset touches it.** After each run the agent reports the model, input and output tokens, cost and time taken. The backend adds the decision and payout from its own records, so the agent cannot report a different one.

**The cost is the one OpenRouter reports.** It arrives with each reply, so there is no price list to maintain. If a reply has none, the cost is saved as unknown, not as zero.

**The model is saved as the one asked for.** `openrouter/free` can answer with a different model each time, so it appears as one point called `openrouter/free`.

**The answer key stays outside the app.** Only the scoring command reads `data/evals/`. It saves totals per model. The backend never loads the answers, and no API returns them.

**A score uses each model's latest run on each claim.** Runs that ended with no decision are left out. A point covering fewer than 25 claims says so, such as "(8 of 25)", because it is not a fair comparison with a full run.

**Your current database is kept.** The new tables are added on startup if they are missing.

**shadcn/ui code has to pass the same checks as ours.** shadcn copies component source into the project, and some of it will not pass the strict lint rules as generated. I will change the code, not the rules or the coverage settings. If a rule cannot be met that way, I will stop and ask.

## Phase 1: Brand and shadcn/ui

Add Tailwind and shadcn/ui, set the muted colors as theme colors for light and dark mode, and load only Google Sans and Unbounded. This goes first so that later screens are built in the new style.

- [x] `npm run check` passes, with no rule turned off and no file excluded
- [x] In the browser (Playwright MCP): computed fonts are Unbounded on page headings and Google Sans everywhere else, including numbers and claim ids
- [x] `grep -rnE "JetBrains|Instrument" dashboard` finds nothing
- [x] Screenshots in light and dark mode show the muted colors, and cards have no outline

## Phase 2: Screens on shadcn/ui

Move the queue, claim and instructions screens to shadcn's table, card, badge, button and select. They show the same information and behave the same.

- [x] Vitest passes, with coverage of 80% or more
- [x] The existing end-to-end tests pass: queue, claim, live steps, sign-off and read-only instructions
- [x] In the browser: all three screens work at a narrow and a wide width, with no console errors

## Phase 3: Run history

A `runs` table, the operations `add_run` and `list_runs`, and the agent reporting each run, including ones that fail.

- [x] With a stub model that reports tokens and cost, a run is saved with the model, tokens, cost, time, decision and payout
- [x] A run that fails or records no decision is saved with no decision
- [x] A reply with no cost is saved as unknown cost
- [x] Starting the backend on the current `undercover.db` adds the table and keeps the claims

## Phase 4: Resets

The operations `reset_claims` and `reset_sign_offs`, and a button for each on the queue screen with a confirmation dialog. The agent gets no tool for either.

- [x] Reset all claims leaves 25 claims `waiting`, with no decisions, payments, sign-offs or steps
- [x] Reset all sign-offs returns signed-off claims to `waiting_sign_off`, removes their payments and keeps their decisions
- [x] Payments of $1,000 or less survive a sign-off reset
- [x] Both return 409 while a claim is in progress, and the dashboard shows why
- [x] Run history is unchanged by both
- [x] In the browser: Cancel in the dialog changes nothing

## Phase 5: Scoring and the chart

`uv run -m backend.score` compares the run history with the handlers' decisions and saves a score per model. `list_model_scores` serves them to a new Models screen with the chart and table in the spec. A match means the same decision and the same payout, to the cent.

To write the scorer I need the field names in `data/evals/decisions.json`. I will print the field names only, not the answers.

- [x] Tests use a made-up answer file and cover: a match, a wrong decision, a wrong payout, repeated runs, unknown cost and a free model
- [x] A test shows that starting the backend never imports the scorer
- [x] No API response contains a handler's decision for a claim
- [x] In the browser: the chart has a log cost axis, labeled points, provider colors with a legend, the shaded area and the dotted line
- [x] In the browser: a free model sits at the left edge marked "Free", and a partial score shows its claim count
- [x] With no scores, the screen says how to make them

## Phase 6: Real runs and handover

Reset the claims, run the queue with each model and score them. This spends OpenRouter credit: 25 claims for each paid model. I will use `openai/gpt-6-luna` and `openrouter/free` unless you name others. A free model may not finish the queue within its daily allowance, and its point will then show how many claims it covers.

- [ ] The chart has a point for each model run, matching the table
- [ ] Each table figure matches the run history
- [ ] `docs/STATUS.md` has the new commands, and they work as written
- [ ] `npm run check` passes

## Questions for your review

1. Is "intelligence" right as the share of claims matching the handlers? The reference chart uses a published general score instead.
2. Which models do you want to compare? More paid models cost more.
3. If a run is killed (for example by closing the terminal), its claim stays in progress and blocks both resets. Should Reset all claims clear it anyway? The spec currently says no.
