# Pilot – Charles Manzo

## What I did
Built the UnderCover claims pilot with Claude Code, following my docs/PLAN.md, in six phases:
1. Backend database and read operations
2. Decisions, payments and sign-off in the backend
3. The UnderCover Agent
4. Dashboard queue and claim pages
5. Live agent steps, handler sign-off and the instructions page
6. End-to-end Playwright tests and handover

Extra: the dashboard is always in dark mode, with Sea Green accents.

Then I ran the agent over the whole queue (`uv run -m agent`) and reviewed its decisions in the dashboard.

## How to run it
- `npm run dev` – backend on port 8000, dashboard on http://localhost:5173
- `npm run reset` – reset the database to the data in data/
- `uv run -m agent` – work every waiting claim in queue order
- `uv run -m agent CLM-1001` – work one claim
- `npm run check` – run every check

## Takeaways
- (escribe aquí lo que aprendiste)
- (por ejemplo: qué funcionó bien al trabajar por fases, qué te sorprendió del agente)

## My repo
https://github.com/charlesmanzo/undercover/tree/week1day3-cmanzo


