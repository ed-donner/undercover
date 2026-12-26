# Harness plan

Five phases. Each builds on the last. `npm run check` is green before every commit.

---

## Phase 1 — Claims manual

Add the claims manual as a tool the agent can look up section by section, and update the instructions to use it.

### Backend

- `backend/main.py`: at startup, parse `data/claims_manual.md` into sections by splitting on `\n## ` headings. Each section has an `id` (the leading number, e.g. `"7"`), a `title` (e.g. `"Interpretation notes"`) and a `text` body.
- `GET /api/claims-manual` → `[{"id": "1", "title": "Purpose and scope"}, …]` — the index.
- `GET /api/claims-manual/{section_id}` → `{"id": "7", "title": "Interpretation notes", "text": "…"}` — one section. 404 if not found. Accept the bare number (`"7"`) and also `"7."` or `"7. Interpretation notes"` by normalising the input to the leading number.

### Agent

- `agent/tools.py`: add `get_manual_section(section: str) -> str` to `make_tools`. It calls `GET /api/claims-manual/{section}` and returns the `text`. Docstring: "Get a section of the claims handling manual. Pass the section number, e.g. `"7"` for Interpretation notes or `"9"` for Repeat claims."
- The tool is not claim-specific; add it alongside the existing six tools.

### Instructions

- `backend/instructions.md`: at the end of the existing "1. Read everything first", add a paragraph:

  > After reading the claim, the policy, the claim history and the policy wording, read the sections of the claims manual that apply. Use `get_manual_section` with the section number. Read section 7 (Interpretation notes) for baggage, delay and adventure sports claims. Read section 9 (Repeat claims) if the customer has two or more earlier claims. Read section 10 (Meals without receipts) for trip delay claims with meal expenses. Read other sections as the claim needs them. The manual covers what the wording leaves open; it does not change what the wording decides.

- Remove "The claims manual. The agent works from the policy wording alone." from the "Not for now" section of `docs/SPEC.md`. Add the manual to the sentence describing what the agent reads.

### Tests

- [x] `GET /api/claims-manual` returns a list that includes `{"id": "7", "title": "Interpretation notes"}`.
- [x] `GET /api/claims-manual/7` returns JSON with `"text"` containing `"Unattended belongings"`.
- [x] `GET /api/claims-manual/9` returns JSON with `"text"` containing `"third claim"`.
- [x] `GET /api/claims-manual/99` returns 404.
- [x] `GET /api/claims-manual/7.` and `GET /api/claims-manual/7.%20Interpretation%20notes` both return the same section as `/7`.
- [x] `make_tools(client, "CLM-1001")` returns seven tools, the last being `get_manual_section`.
- [x] Invoking `get_manual_section` with `"7"` via a `TestClient` returns text containing `"Unattended belongings"`.
- [x] `npm run check` is green.

---

## Phase 2 — Run tracking

Add the backend tables and endpoints that record a run and its to-do list. No change to `__main__.py` yet.

### Schema

Add two tables to `backend/db.py`, created alongside the existing tables:

```sql
CREATE TABLE IF NOT EXISTS runs (
    run_id    TEXT    PRIMARY KEY,
    created_at TEXT   NOT NULL,
    cap        INTEGER
);

CREATE TABLE IF NOT EXISTS run_items (
    run_id    TEXT    NOT NULL REFERENCES runs(run_id),
    claim_id  TEXT    NOT NULL REFERENCES claims(claim_id),
    status    TEXT    NOT NULL DEFAULT 'todo',
    result    TEXT,
    attempts  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, claim_id)
);
```

`status` values: `todo`, `in_progress`, `done`, `for_handler`.

### Endpoints (all in `backend/main.py`)

- `POST /api/runs` body `{"cap": int | null}` → creates a run with a UUID `run_id` and `created_at` as an ISO timestamp. Returns the run object.
- `GET /api/runs/current` → returns the most recently created run with its items as `{"run_id": "…", "created_at": "…", "cap": …, "items": [{…}, …]}`. 404 if no runs exist.
- `POST /api/runs/{run_id}/items` body `{"claim_ids": ["CLM-1001", …]}` → creates one `todo` item per claim (idempotent: skip existing). Returns the list of items.
- `PUT /api/runs/{run_id}/items/{claim_id}` body `{"status": "…", "result": "…", "attempts": N}` → updates one item. Returns the updated item. 404 if the run or item does not exist.
- `POST /api/claims/{claim_id}/reset` → moves the claim from `in_progress` back to `waiting`. Returns the updated claim. 409 if the claim is not `in_progress`. 404 if not found.

### Tests

- [x] `POST /api/runs` with `{"cap": 5}` returns `{"run_id": "…", "cap": 5}`.
- [x] `GET /api/runs/current` returns 404 when no run exists.
- [x] After creating two runs, `GET /api/runs/current` returns the second.
- [x] `POST /api/runs/{run_id}/items` with `["CLM-1001", "CLM-1002"]` returns two items with `status == "todo"`.
- [x] Calling the same endpoint again does not duplicate the items.
- [x] `PUT /api/runs/{run_id}/items/CLM-1001` with `{"status": "done", "result": "approve $420.00", "attempts": 1}` → item is updated.
- [x] `GET /api/runs/current` after the update reflects the new status.
- [x] `POST /api/claims/CLM-1001/reset` after a `start` call returns `{"state": "waiting"}`.
- [x] `POST /api/claims/CLM-1001/reset` on a `waiting` claim returns 409.
- [x] `POST /api/claims/CLM-1001/reset` on a `decided` claim returns 409.
- [x] `npm run check` is green.

---

## Phase 3 — Queue orchestration and cap

Rewrite `__main__.py` to create a run, build a to-do list and work claims with an optional cap. Single-claim mode keeps its existing behaviour.

### CLI

- `uv run -m agent` — work every waiting claim (no cap, no run created in queue mode; keep existing single-print behaviour for now — single claim never creates a run).
- `uv run -m agent --cap 5` — create a run capped at 5, work those 5 waiting claims in queue order.
- `uv run -m agent CLM-1001` — work one named claim (existing behaviour, no run created).

Parse `sys.argv[1:]` by hand: if the first element starts with `--cap`, read the integer; otherwise treat elements as claim IDs.

### `main()` changes

Replace the existing `main()` with:

```
def main(args, llm=None):
    cap, claim_ids = parse_args(args)   # new helper
    if claim_ids:
        for cid in claim_ids:
            work(cid, llm)
        return
    with backend() as client:
        waiting = [c["claim_id"] for c in client.get("/api/claims").json()
                   if c["state"] == "waiting"]
    batch = waiting[:cap] if cap else waiting
    if not batch:
        print("No waiting claims.")
        return
    with backend() as client:
        run = client.post("/api/runs", json={"cap": cap}).raise_for_status().json()
        run_id = run["run_id"]
        client.post(f"/api/runs/{run_id}/items",
                    json={"claim_ids": batch}).raise_for_status()
    results = []
    for claim_id in batch:
        _update_item(run_id, claim_id, "in_progress", attempts=1)
        work(claim_id, llm)                     # error handling added in phase 4
        with backend() as client:
            claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
        decision = claim["decision"]
        result = (f"{decision['decision']} ${decision['payout']:,.2f}"
                  if decision else "no decision")
        _update_item(run_id, claim_id, "done", result=result, attempts=1)
        results.append(f"{claim_id}: {result}, the claim is {claim['state']}")
    for line in results:
        print(line)
    print(f"Run {run_id}: {len(results)} claim(s).")
```

Add a private `_update_item(run_id, claim_id, status, result=None, attempts=None)` helper that calls `PUT /api/runs/{run_id}/items/{claim_id}`.

### Tests

- [x] `cli.main(["--cap", "2"], model)` with 25 waiting claims works exactly 2 claims and leaves 23 waiting.
- [x] After the run, `GET /api/runs/current` returns a run with `cap == 2` and 2 items, both `done`.
- [x] `cli.main([], model)` with 2 waiting claims works both and prints two lines plus a summary line.
- [x] `cli.main(["CLM-1005"], model)` still prints the single-claim line and creates no run.
- [x] `cli.main(["--cap", "0"], model)` or no waiting claims prints "No waiting claims." and creates no run.
- [x] `npm run check` is green.

---

## Phase 4 — Resilience

Wrap each claim in error handling. A claim that raises before its decision is recorded goes back to `waiting` and is retried once. A claim that fails twice stays `in_progress` and its run item is marked `for_handler`. After the main loop, a final check re-processes any `todo` items left in the run.

### Logic

Replace the inner loop body in `main()` with a call to `_work_with_retry(run_id, claim_id, llm)`:

```
def _work_with_retry(run_id, claim_id, llm):
    for attempt in range(1, 3):          # attempt 1, then 2
        _update_item(run_id, claim_id, "in_progress", attempts=attempt)
        try:
            work(claim_id, llm)
        except Exception as exc:
            with backend() as client:
                claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
            if claim["decision"] is not None:
                # decision recorded despite the exception — treat as done
                _record_done(run_id, claim_id, claim, attempt)
                return
            if attempt == 1:
                with backend() as client:
                    client.post(f"/api/claims/{claim_id}/reset").raise_for_status()
                _update_item(run_id, claim_id, "todo", attempts=attempt)
                continue
            # second failure: give up
            _update_item(run_id, claim_id, "for_handler",
                         result=f"Failed twice: {exc}", attempts=attempt)
            return
        with backend() as client:
            claim = client.get(f"/api/claims/{claim_id}").raise_for_status().json()
        _record_done(run_id, claim_id, claim, attempt)
        return
```

### Final check

After the main loop, before printing the summary:

```
with backend() as client:
    items = client.get(f"/api/runs/{run_id}/items").raise_for_status().json()
remaining = [i["claim_id"] for i in items if i["status"] == "todo"]
for claim_id in remaining:
    _work_with_retry(run_id, claim_id, llm)
```

Add `GET /api/runs/{run_id}/items` → returns the list of items for that run.

### Tests

- [x] When `run()` raises on the first attempt and `work()` is then called on a fresh `in_progress` claim, `_work_with_retry` resets the claim to `waiting`, increments `attempts` to 1 in the item, then retries. Use a stub that raises on the first call and succeeds on the second.
- [x] When `run()` raises on both attempts, the run item ends as `for_handler` with `attempts == 2` and the claim stays `in_progress`.
- [x] When `run()` raises but the claim already has a decision, the item is marked `done` and the claim is not reset.
- [x] The same claim is never decided twice: a second call to `record_decision` on a `decided` claim returns a backend refusal, not a second decision.
- [x] The final check: set up a run with one item stuck in `todo` after the main loop; verify `_work_with_retry` is called for it.
- [x] `npm run check` is green.

---

## Phase 5 — Dashboard and documentation

### Dashboard

Add a "Current run" section to `QueuePage.tsx`.

- Call `GET /api/runs/current` (the page already polls every 2 seconds; add a second `useApi` call).
- If no run exists (404), render nothing.
- If a run exists, render a `<section>` below the existing tiles with a heading "Current run" and a table: Claim, Status, Result, Attempts.
- Use the existing `StateBadge` or a simple status chip: `todo` (grey), `in_progress` (yellow), `done` (green), `for_handler` (red).
- Add `Run`, `RunItem` to `dashboard/src/types.ts`.

### Instructions page

- Add `backend/queue_instructions.md` with a plain-English description of what the Python harness does: creates a run, picks waiting claims up to the cap, works each via a subagent with a fresh context, retries once on error, leaves for a handler after two failures, runs a final check for missed items, and prints a summary.
- `GET /api/queue-instructions` returns `{"text": "…"}` (same shape as `GET /api/instructions`).
- `InstructionsPage.tsx`: fetch both endpoints and render two sections — "Queue runner" and "Claim working" — separated by a heading.

### Documentation

- `docs/SPEC.md`:
  - Under "The UnderCover Agent", add the claims manual to the list of things the agent reads.
  - Under "Rules", add: the queue runs with an optional cap set on the command line.
  - Remove the manual from "Not for now".
  - Update the sign-off limit to $500 everywhere (it was already updated in the backend; check the spec still says $500 and not the old $1,000).
- `docs/TECH_STACK.md`: note that the agent entry point now accepts `--cap N` and creates a run; that the agent reads the claims manual section by section; and that the default model is `deepseek/deepseek-v4.1-flash` with low reasoning effort.
- `docs/STATUS.md`: add a "Harness" section below "The claims portal" describing the new features: queue orchestration, cap, to-do list, claims manual tool, error handling and retry, and the two new instructions endpoints.

### Tests

- [x] `GET /api/queue-instructions` returns `{"text": "…"}` with text that includes "cap".
- [x] `InstructionsPage` renders two headings ("Queue runner" and "Claim working") when both endpoints return text.
- [x] `QueuePage` with a mocked `GET /api/runs/current` renders a table containing `CLM-1001` with status `done`.
- [x] `QueuePage` with a 404 from `GET /api/runs/current` renders no "Current run" section.
- [x] `npm run check` is green.

---

## What done looks like

- `npm run check` is green, with tests on a stub model for each of:
  - the claims manual tool returning a section's text
  - the to-do list stored in the backend and updated as claims are worked
  - the cap limiting a run to N claims with the rest left waiting
  - a failed claim going back in the queue and being tried again
  - a claim that fails twice left `for_handler` in the run
  - a decided claim not retried after an exception
  - the final check re-processing any `todo` items left in the run
- After `uv run -m backend.seed`, `uv run -m agent --cap 5` on the default model works five claims on its own. The dashboard shows the to-do list filling in and being ticked off, and each claim's steps include the manual sections the agent read. The other twenty claims stay waiting.
- `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is.
