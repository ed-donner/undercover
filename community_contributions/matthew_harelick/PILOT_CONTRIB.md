# UnderCover claims pilot (Week 1 Day 3)

The full build changes far more than a pull request here allows, so this contribution is a single write-up that describes the changes and links to the documents in my fork. This keeps the pull request within the line and file limits. It shares documents only, not code.

My documents are in the [docs folder of my fork](https://github.com/mharelick/undercover/tree/week1day3-pilot/docs).

## What was built

Full file: [docs/STATUS.md](https://github.com/mharelick/undercover/blob/week1day3-pilot/docs/STATUS.md)

- A FastAPI and SQLite backend that holds the claims and blocks payouts over $1,000 until a handler signs off.
- A LangChain agent, run from the command line, that works one claim or the whole queue.
- A React dashboard with the queue, each claim, the agent's steps, sign-off and the instructions.

## What I changed in the requirements

### Brand

Easier colors and fonts to read. Full file: [docs/BRAND.md](https://github.com/mharelick/undercover/blob/week1day3-pilot/docs/BRAND.md)

| Item | Before | After |
|---|---|---|
| Accent font | Instrument Serif | Source Serif 4, upright |
| Primary | Sea Green `#06D6A0` | Pale Mint `#B4F3E2` |
| Secondary | Marigold `#FFC145` | Marigold `#FFE27A` |
| Tertiary | Coral `#F78C6B` | Coral `#FFB5A0` |
| Alert | Raspberry `#EF476F` | Deep Red `#B00020` |

### Code standards

Full file: [docs/CODE_STANDARDS.md](https://github.com/mharelick/undercover/blob/week1day3-pilot/docs/CODE_STANDARDS.md)

- Handle each exception once, where its effect can be contained, and report it. Stop only when no work can be done.
- Python code always uses type annotations, with data types based on what they represent.
- TypeScript validates every API response with Zod and derives the type from the schema.

### Spec

Full file: [docs/SPEC.md](https://github.com/mharelick/undercover/blob/week1day3-pilot/docs/SPEC.md)

- An agent status in the title row: Disconnected, Connected, or Can't connect with a reason.
- A claim that can't be finished goes back to its original state.
- Each page has its own address, so the browser's back button and reload work.

## What testing and review added

Full file: [docs/PLAN.md](https://github.com/mharelick/undercover/blob/week1day3-pilot/docs/PLAN.md)

- A Disconnected status, so that Can't connect is used only for problems.
- Changes pushed to the dashboard as they happen, after claim steps appeared before the status changed.
- Page addresses, after the back button left the dashboard.
- A regression check that must pass before work counts as finished.
- A list of known risks that were accepted for the pilot, in [docs/RISKS.md](https://github.com/mharelick/undercover/blob/week1day3-pilot/docs/RISKS.md).

## Results

- 87 Python tests, 27 dashboard tests and 13 browser tests passed.
- With a real model, all 25 claims were worked: 22 decided and 3 waiting for sign-off.
- The accuracy of the decisions has not been scored.
- Tested on a Mac only.

## Takeaways

- Modified the brand colors and fonts for a better look and feel. The changes address some vision accessibility issues.
- The connection to the LLM can fail silently, without notice to the user. Added an alert system to make it clear when it is disconnected, connected or having a problem.
- Added and mandated a full regression test before we are "FINISHED".
