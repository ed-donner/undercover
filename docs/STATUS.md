# Status

The UnderCover claims pilot is implemented. A fresh SQLite database starts with 25 waiting claims. The dashboard shows claim evidence, decisions and citations, agent activity, and read-only instructions.

## Run locally

Use Python 3.12, uv, and Node 26. From the repo root, install dependencies and start the app.

```sh
uv sync
npm install
npm run dev
```

Open the dashboard at `http://localhost:5173`. The FastAPI operations are documented at `http://127.0.0.1:8000/docs`. SQLite defaults to `undercover.sqlite3` in the repo root. Set the `UNDERCOVER_DB` environment variable before starting the backend to use a different file.

## Run the UnderCover Agent

Set `OPENROUTER_API_KEY` in the repo root's `.env`. The default is `openai/gpt-6-luna` with low reasoning effort. Set `MODEL_NAME` in `.env` to use another model, such as `openrouter/free`.

Run these commands from a second terminal while the app is up.

- `uv run -m agent CLM-1001` works one claim.
- `uv run -m agent` works all waiting claims in queue order.

The queue reports Approved, Declined or Referred after a decision is complete. An approval over $1,000 appears as Waiting for sign-off. Open the claim, choose an eligible handler, and select **Sign off and pay**. If payment fails after sign-off, the saved approval and sign-off stay visible and **Retry simulated payment** is available. All payments are simulated and recorded in SQLite.

## Verify

- `npm run check` runs Python and TypeScript checks and the Playwright suite.
- `npm run e2e` verifies the browser flow against isolated, temporary SQLite databases. Agent runs in tests use a scripted model.
- For a browser walkthrough through an MCP client, use `npx -y @playwright/mcp@latest --headless` as the Playwright MCP server command.

The pilot verification passed on macOS with 34 Python tests, 15 Vitest tests and 5 Playwright tests. Coverage was 97.71% for Python and 96.72% for TypeScript statements. The Playwright MCP walkthrough also verified live activity, completed outcomes, and sign-off with payment recovery.
