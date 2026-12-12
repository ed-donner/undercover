# UnderCover Phase Guide — Ed Donner's "AI FDE" course, 15 days / 3 weeks

This file is your structured study and build plan for the `undercover` repo. It turns the course's README, AGENTS.md, the per-week guides (`guides/for_agents/AGENT_GUIDE_WEEK{1,2,3}.md`), `setup/INSTRUCTIONS.md`, `docs/PROCESS.md` and every product brief in `labs/` into one sequential checklist: what to read, which files to open, which labs to run, which brief to copy into `docs/`, which plan file to write, the per-phase checkpoints, and the git checkpoints (branches) for each day.

Work through it top to bottom. Do not jump into `backend/` or `agent/` before Day 3 — the first two days are labs and setup only.

---

## 0. Before Day 1 — orientation and setup

**Where you are:** on branch `main`, clean tree. `main` = the starting point: setup, labs, guides, data, and the product's documents and skeleton *before* the Week 1 Day 3 build. All day branches exist on `origin` (`week1day3-end` … `week3day5-end`).

**Read first (in full, in this order):**
1. `README.md` — the whole course, every day, every branch
2. `AGENTS.md` — how you and the coding agent build, the docs-first rule, the folder map
3. `setup/INSTRUCTIONS.md` — tool installs, clone, `.env`, coding agent, Playwright MCP
4. `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/CODE_STANDARDS.md`, `docs/PROCESS.md`, `docs/BRAND.md`, `docs/STATUS.md` — the product's own documents (the "customer requirements")

**Setup checklist (Week 1 Day 1, `setup/INSTRUCTIONS.md`):**
- [ ] VS Code + Git + Node v24+ + uv installed; `git --version`, `node --version`, `npm --version`, `uv --version` all print
- [ ] VS Code extensions: Python (Microsoft), Jupyter (Microsoft)
- [ ] Repo cloned (keep it out of OneDrive/iCloud sync folders)
- [ ] `uv sync` run at repo root → creates `.venv`
- [ ] `.env` created at repo root with `OPENROUTER_API_KEY=sk-or-v1-…` (never commit it; it is not in git)
- [ ] `setup/setup.ipynb` opened with the `.venv` kernel
- [ ] Coding agent installed (Claude Code, Codex, or OpenCode — OpenCode Zen is the free route)
- [ ] `npm install` at repo root (dashboard packages, pre-commit hook, Playwright Chromium)
- [ ] Playwright MCP server added to your coding agent (see `setup/INSTRUCTIONS.md`)

**Key commands:**
| Command | What it does |
|---|---|
| `uv sync` | install Python deps into `.venv` (always `uv run`, never `python3`) |
| `npm install` | install Node deps + pre-commit hook + Playwright browsers |
| `npm run dev` | start backend + dashboard (+ agent service from Week 2 Day 3) |
| `npm run check` | ruff + pyright + pytest@80% + ESLint + Prettier + tsc + vitest@80% + Playwright |
| `uv run -m agent` | work the whole waiting claim queue |
| `uv run -m agent CLM-1001` | work one claim |
| `uv run -m backend.seed` | reseed the SQLite queue (tests only; until Week 2 Day 3) |
| `npm run seed` | reseed Supabase (from Week 2 Day 3) |
| `uv run monitor.py` | show AWS spend (Week 3) |

**Hard rules (`docs/PROCESS.md`):** never `git commit --no-verify`; never push to `origin`; tests never call a model (use a stub model); never open `data/evals/` unless asked; keep `docs/STATUS.md` up to date; every `package.json` script must be a `uv run` command or a `.mjs` file; commit each change after checking it; `npm run check` before handing work over.

**Free route:** set `MODEL_NAME=openrouter/free` in `.env`. Most labs have a `*free.ipynb` twin; Week 3 uses Render instead of AWS (see `guides/for_agents/AGENT_GUIDE_FREE.md`). API cost target: about $10 typical, $0 on the free route.

---

## How every build day works

From `docs/PROCESS.md` and `AGENTS.md`:

1. **Plan step** — "Please plan <the work>" → write `docs/PLAN.md` (pilot) or `docs/PLAN_<NAME>.md` (later builds), with 5–6 phases, each phase having verifiable checkbox success criteria (tests that pass, commands and output, API responses, browser pages checked via the Playwright MCP server). Write no code. Stop and review the plan.
2. **Implement step** — "Please implement the plan for <the work>" → build the phases in order. For each phase: build it with tests → check every success criterion and fix failures → tick the criteria off in the plan file → update `docs/STATUS.md` → commit. When the last phase is done, run `npm run check` and report.

**Branch strategy:** work on `main` or your own branch. Checkout Ed's day branches for reference only (`git checkout week1day5-start`, `week1day5-end`). Commit your work before switching branches. After switching: `uv sync` and `npm install`; read `docs/STATUS.md` on that branch for how to run it. Use `git checkout`, never `git switch`.

---

## Week 1 — Become an AI Engineer

### Day 1: Path to FDE
**Goal:** understand what an FDE is; run the first agent from first principles; finish environment setup.

- Read: `README.md` "Week 1 Day 1"; `guides/for_agents/AGENT_GUIDE_WEEK1.md` (Day 1 section)
- Lab: `setup/setup.ipynb` — builds an agent from plain OpenAI SDK calls to `openrouter/free`, one tool `read_web_page`, a loop of up to 25 steps, solving the maze at `maze.edwarddonner.com`
- Checkpoints:
  - [ ] `setup/setup.ipynb` runs end to end on the `.venv` kernel
  - [ ] `.env` has `OPENROUTER_API_KEY`; free-model privacy switches checked at openrouter.ai/settings/privacy
  - [ ] All four version checks print (`git`, `node`, `npm`, `uv`)
- Files touched: none in the product; setup + lab only.

### Day 2: Frontier LLMs & Agents
**Goal:** see that an agent is not always the answer; compare models on a claims task.

- Read: `AGENT_GUIDE_WEEK1.md` Day 2
- Lab: `labs/week1day2.ipynb` (paid, a few cents) or `labs/week1day2free.ipynb` (free models)
  - Decide claims with structured outputs on GPT-6 Luna and Gemini 3.5 Flash Lite
  - Same job as a LangChain `create_agent` agent with tools `get_policy` and `record_decision`
- Assignment: find the cheapest model that gets ≥15 of 25 claims right with the agent
- Checkpoints:
  - [ ] Lab runs; you can explain why the agent took longer, cost more, and did no better than a single call
  - [ ] You know the five "manual" claims will fail here (they need `data/claims_manual.md`, which this lab lacks)
- Files touched: lab notebooks only. No product change.

### Day 3: Coding Agents & ADLC — BUILD: the pilot
**Goal:** build the whole UnderCover pilot (backend, dashboard, first agent) from `docs/SPEC.md`.

- Read: `docs/SPEC.md` (this IS the brief today), `AGENT_GUIDE_WEEK1.md` Day 3, `docs/PROCESS.md`
- Workflow:
  1. "Please plan the pilot" → write `docs/PLAN.md` (6 phases, checkboxes each)
  2. Review plan → "Please implement the plan for the pilot"
  3. Build phase by phase; per phase: build + tests → verify criteria → tick → update `docs/STATUS.md` → commit
  4. Finish: `npm run check`, report
- What the pilot adds: FastAPI + SQLite backend, React dashboard (queue, claim pages, agent's steps), LangChain agent whose tools call the backend API; `uv run -m agent` works the queue; `uv run -m agent CLM-1001` works one claim
- Commands: `npm install`, `npm run dev` (dashboard at `localhost:5173`), `uv run -m agent`, `uv run -m backend.seed`, `npm run check`
- Checkpoints (`docs/STATUS.md` on `week1day3-end`):
  - [ ] `GET /api/health` returns `{"status":"ok"}`
  - [ ] Dashboard shows the claims queue with each claim's state
  - [ ] Claim page shows the agent's decision and reasons, step by step
  - [ ] `uv run -m agent CLM-1001` decides one claim end to end
  - [ ] `npm run check` is green
- Reference branch: `git checkout week1day3-end` (Ed's pilot — read-only reference while building)

### Day 4: Open-Source, Local, Token Cost
**Goal:** compare open-weight and local models on cost, accuracy, speed; no product build today.

- Lab: `labs/week1day4.ipynb`, `week1day4free.ipynb`, `week1day4cpu.ipynb`
- Checkpoints:
  - [ ] You can read a Pareto-frontier chart of accuracy vs cost vs time
  - [ ] You know approving every claim ≈ 60% decision accuracy
- Files touched: lab notebooks only.

### Day 5: Harness Engineering — BUILD: the agent's harness
**Goal:** move from prompt engineering to harness engineering; the agent organizes its own work.

- Read: `labs/week1day5_product_HARNESS.md` → copy to `docs/HARNESS.md`; `AGENT_GUIDE_WEEK1.md` Day 5
- Labs: `labs/week1day5_lab1.ipynb`, `labs/week1day5_lab2.ipynb` / `week1day5_lab2free.ipynb`
- Build: `docs/HARNESS.md` → `docs/PLAN_HARNESS.md` → implement (5–6 phases)
- What it adds: queue agent keeps a to-do list shown on the dashboard; `work_claim` helper works each claim in a fresh context and reports one line; tools search and read sections of the policy wording and claims manual; `uv run -m agent --cap 5` works five claims; a failed claim goes back in the queue, a second failure leaves it for a handler
- Checkpoints ("what done looks like"):
  - [ ] `npm run check` green, tests on a stub model for: to-do list stored and shown, cap on a run, failed claim does not stop the run, failed claim goes back and is retried, claim failing twice left for a handler, check for missed claims
  - [ ] After reseeding, a 5-claim capped run works five claims alone; dashboard shows the to-do list filling and being ticked off; each claim's steps including sections read; other claims stay waiting
  - [ ] `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/STATUS.md` updated
- Reference branches: `week1day5-start` / `week1day5-end`

**End of Week 1 milestone:** a working pilot with a harness.

---

## Week 2 — Become an AI Architect

### Day 1: Agent Architecture, Evals, Observability
**Goal:** measure before you automate; traces and scores in Langfuse.

- Read: `AGENT_GUIDE_WEEK2.md` Day 1
- Lab: `labs/week2day1.ipynb` / `week2day1free.ipynb` — the 25 harder claims (CLM-1201–1225); trace in Langfuse; score a baseline; add the Python payout tool `calculate_payout` and compare experiments
- Checkpoints:
  - [ ] Free Langfuse Cloud account; its three keys in `.env`
  - [ ] You can explain: wrong decisions/amounts fell from 36 to 8 of 75 across Ed's three runs with the payout tool
  - [ ] You know an approval over $1,000 is held for sign-off, NOT referred
- No product build today.

### Day 2: Agentic RAG, MCP, Memory
**Goal:** agents that look up facts themselves; long-term memory.

- Read: `AGENT_GUIDE_WEEK2.md` Day 2
- Lab: `labs/week2day2.ipynb` / `week2day2free.ipynb` — 25 even harder claims needing outside facts; assistant stores facts via Qdrant MCP server; claim agent searches them read-only
- Checkpoints:
  - [ ] Agent with memory beats without
  - [ ] You can explain precision, recall, mean reciprocal rank for retrieval
- No product build today.

### Day 3: Durable State & Human in the Loop — BUILD: DURABLE
**Goal:** work that survives a restart; sign-off that resumes a paused claim.

- Read: `labs/week2day3_product_DURABLE.md` → copy to `docs/DURABLE.md`; `AGENT_GUIDE_WEEK2.md` Day 3
- Lab: `labs/week2day3.ipynb` / `week2day3free.ipynb` — free Supabase project; rebuild claim agent as hand-written LangGraph graph with `PostgresSaver`; pause CLM-1003 for approval and resume
- Build: `docs/DURABLE.md` → `docs/PLAN_DURABLE.md` → implement
  - Records move to Supabase; claim agent becomes hand-written LangGraph graph with `durability="sync"`
  - Handler sign-off on the dashboard resumes the graph so the agent pays
- Checkpoints:
  - [ ] `npm run check` green with `.env` moved out of the way
  - [ ] Payout operation; pause before payout over the limit; sign-off resumes claim and pays once
  - [ ] Interrupted runs carry on; claim failing with error starts afresh
  - [ ] `npm run seed` resets the queue in Supabase now
- Reference branches: `week2day3-start` / `week2day3-end`

### Day 4: Agent Swarms — BUILD: SWARM
**Goal:** many claim agents in parallel; scoreboard to see how well the agent is doing.

- Read: `labs/week2day4_product_SWARM.md` → copy to `docs/SWARM.md`; `AGENT_GUIDE_WEEK2.md` Day 4
- Lab: `labs/week2day4.ipynb` / `week2day4free.ipynb` — dispatcher with `Send`, `max_concurrency`
- Build: `docs/SWARM.md` → `docs/PLAN_SWARM.md` → implement
  - `agent/dispatcher.py`: LangGraph graph with no model, one `Send` per claim
  - Scoreboard page comparing evaluations
- Checkpoints:
  - [ ] Never more than N claims at once; rate-limit/timeout claim carries on as same attempt
  - [ ] Failing claim retried once, twice → left for handler; second start refused (409)
  - [ ] Evaluation of queue set and held-out tiny five appear on scoreboard
- Reference branches: `week2day4-start` / `week2day4-end`

### Day 5: Self-Improvement, RSI — BUILD: IMPROVE
**Goal:** an improver agent proposes changes; handlers sign in; configuration in versions.

- Read: `labs/week2day5_product_IMPROVE.md` → copy to `docs/IMPROVE.md`; `AGENT_GUIDE_WEEK2.md` Day 5
- Lab: `labs/week2day5.ipynb` / `week2day5free.ipynb` — calibrate Jev judge; Supabase Auth setup
- Build: `docs/IMPROVE.md` → `docs/PLAN_IMPROVE.md` → implement
  - Handler sign-in (only Dana can sign off >$1,000 / run rounds / change settings from `week2day5-end`)
  - Configuration versions with diffs; Settings page; Jev in evaluations; improvement rounds
- Checkpoints:
  - [ ] Version kept / rolled back by the rule; no grade → rolled back
  - [ ] Improv­er's view holds nothing from held-out set but scores; proposal changes nothing until approved
  - [ ] E2E: sign in, approve a proposal through the API, change a setting, switch theme
  - [ ] Live: two rounds as Dana; dispatch at N=25 on current version
- Reference branches: `week2day5-start` / `week2day5-end`

**End of Week 2 milestone:** evaluated, durable, self-improving agent with handler sign-in and a scoreboard.

---

## Week 3 — Become an AI FDE

### Day 1: AI Solutions Architect
**Goal:** lead from discovery to metrics to governance; set up production infrastructure.

- Read: `AGENT_GUIDE_WEEK3.md` Day 1
- Lab: `labs/week3day1.ipynb` (AWS) / `week3day1free.ipynb` (Render) — AWS account, MFA on root, IAM user, $10 monthly budget
- Checkpoints:
  - [ ] AgentCore answers; budget alerts configured
  - [ ] `uv run monitor.py` shows AWS spend
- No product build today.

### Day 2: Security, Guardrails, API Gateways — BUILD: SECURE
**Goal:** lock the agent down before it gets a public address; four phases (`docs/PLAN_SECURE.md`).

- Read: `labs/week3day2_product_SECURE.md` → copy to `docs/SECURE.md`; `AGENT_GUIDE_WEEK3.md` Day 2
- Labs: `week3day2_lab{1,2}.ipynb` / `…free` — CLM-1901 prompt injection; deploy app to Lambda/Render; AgentCore Gateway; Cedar Policy
- Build: `docs/SECURE.md` → `docs/PLAN_SECURE.md` → implement, one phase per step:
  1. API key for the agent: `UNDERCOVER_API_KEY` in `.env`; `X-API-Key` header on agent-side routes
  2. Check for hidden instructions: second model reads customer-written fields before first model call
  3. Agent's own API: `GET /api/agent/openapi.json` with exactly 8 operations
  4. Ready for Lambda: Mangum handler, Lambda package <50MB zipped
- Checkpoints:
  - [ ] Tests: agent route no key / wrong key / right key; shared read with key / handler sign-in / neither
  - [ ] CLM-1901 referred with the check's reason
  - [ ] Sign-off pays a held payout once; Lambda handler test passes
- Reference branches: `week3day2-start` / `week3day2-end`

### Day 3: Enterprise Context Layer & Integrations — BUILD: CONTEXT
**Goal:** claim agent's tools go through the Gateway; business data behind the Gateway as context layer.

- Read: `labs/week3day3_product_CONTEXT.md` → copy to `docs/CONTEXT.md`; `AGENT_GUIDE_WEEK3.md` Day 3
- Lab: `labs/week3day3.ipynb` / `week3day3free.ipynb` — update app on Lambda, deploy context layer as second Lambda
- Build: `docs/CONTEXT.md` → `docs/PLAN_CONTEXT.md` → implement, 5 phases:
  1. Tools from the Gateway when `UNDERCOVER_GATEWAY_URL` set
  2. Context layer: own FastMCP MCP server at `/mcp` serving the 7 files in `context/`
  3. Complete decision record (claims manual §14)
  4. Memory of each customer (`UNDERCOVER_MEMORY_ID`)
  5. Every step on the claim page
- Checkpoints:
  - [ ] Tests: each context tool against real `context/` files
  - [ ] Live: `uv run -m agent CLM-1005` then `CLM-1006`; dispatch at N=25; tiny evaluation
- Reference branches: `week3day3-start` / `week3day3-end`

### Day 4: Production Deployment — BUILD: RUNTIME
**Goal:** the agent becomes an AgentCore app (same on laptop and Runtime); send-back reviews return.

- Read: `labs/week3day4_product_RUNTIME.md` → copy to `docs/RUNTIME.md`; `AGENT_GUIDE_WEEK3.md` Day 4
- Labs: `week3day4_lab{1,2}.ipynb` / `…free` — install AgentCore CLI; deploy agent to Runtime
- Build: `docs/RUNTIME.md` → `docs/PLAN_RUNTIME.md` → implement, 4 phases:
  1. Claim approval comes back: `interrupt()` pause for sign-off; `resume_claim` operation
  2. Sign off or send back: two buttons on claims waiting for sign-off
  3. Agent as AgentCore app: `agent/entrypoint.py`; `runtime/main.py`
  4. App keeps one run at a time: lock in the app
- Checkpoints:
  - [ ] Tests: AgentCore app via Starlette TestClient
  - [ ] Live: dispatch at N=25; Dana sends one over-limit claim back with a note
- Reference branches: `week3day4-start` / `week3day4-end`

### Day 5: Capstone — BUILD: COPILOT
**Goal:** the UnderCover Copilot — a handler's agent in a dashboard sidebar; handover conversation; everything on AWS.

- Read: `labs/week3day5_product_COPILOT.md` → copy to `docs/COPILOT.md`; `AGENT_GUIDE_WEEK3.md` Day 5
- Labs: `week3day5_lab{1,2}.ipynb` / `…free` — deploy everything to AWS; handover as Dana; teardown
- Build: `docs/COPILOT.md` → `docs/PLAN_COPILOT.md` → implement, 5–6 phases
- Checkpoints:
  - [ ] `npm run check` green with stub model + stand-ins
  - [ ] Live: five-question handover as Dana after reseed
  - [ ] Teardown: run Lab 2; deactivate IAM user's access key
- Reference branches: `week3day5-start` / `week3day5-end`

**End of Week 3 milestone:** finished product — UnderCover Copilot in production on AWS (or Render on the free route).

---

## Day-by-day summary table

| Week | Day | Topic | Lab file(s) | Build | Brief → docs | Plan file |
|---|---|---|---|---|---|---|
| 1 | 1 | Path to FDE | `setup/setup.ipynb` | — | — | — |
| 1 | 2 | Frontier LLMs & Agents | `week1day2.ipynb` / `week1day2free.ipynb` | — | — | — |
| 1 | 3 | Coding Agents & ADLC | — | Pilot | `docs/SPEC.md` (is the brief) | `docs/PLAN.md` |
| 1 | 4 | Open-source, local, token cost | `week1day4.ipynb` / `…free` / `…cpu` | — | — | — |
| 1 | 5 | Harness Engineering | `week1day5_lab{1,2}.ipynb` / `…free` | Harness | `week1day5_product_HARNESS.md` → `docs/HARNESS.md` | `docs/PLAN_HARNESS.md` |
| 2 | 1 | Architecture, evals, observability | `week2day1.ipynb` / `…free` | — | — | — |
| 2 | 2 | Agentic RAG, MCP, memory | `week2day2.ipynb` / `…free` | — | — | — |
| 2 | 3 | Durable state, human in loop | `week2day3.ipynb` / `…free` | Durable | `week2day3_product_DURABLE.md` → `docs/DURABLE.md` | `docs/PLAN_DURABLE.md` |
| 2 | 4 | Agent swarms | `week2day4.ipynb` / `…free` | Swarm | `week2day4_product_SWARM.md` → `docs/SWARM.md` | `docs/PLAN_SWARM.md` |
| 2 | 5 | Self-improvement, RSI | `week2day5.ipynb` / `…free` | Improve | `week2day5_product_IMPROVE.md` → `docs/IMPROVE.md` | `docs/PLAN_IMPROVE.md` |
| 3 | 1 | AI Solutions Architect | `week3day1.ipynb` / `…free` | — | — | — |
| 3 | 2 | Security, guardrails, gateways | `week3day2_lab{1,2}.ipynb` / `…free` | Secure | `week3day2_product_SECURE.md` → `docs/SECURE.md` | `docs/PLAN_SECURE.md` |
| 3 | 3 | Context layer & integrations | `week3day3.ipynb` / `…free` | Context | `week3day3_product_CONTEXT.md` → `docs/CONTEXT.md` | `docs/PLAN_CONTEXT.md` |
| 3 | 4 | Production deployment | `week3day4_lab{1,2}.ipynb` / `…free` | Runtime | `week3day4_product_RUNTIME.md` → `docs/RUNTIME.md` | `docs/PLAN_RUNTIME.md` |
| 3 | 5 | Capstone | `week3day5_lab{1,2}.ipynb` / `…free` | Copilot | `week3day5_product_COPILOT.md` → `docs/COPILOT.md` | `docs/PLAN_COPILOT.md` |

---

## Process flow (every build day)

```
Read the day's guide (AGENT_GUIDE_WEEKx.md)
        ↓
Run the day's lab(s) in labs/  (free variant if MODEL_NAME=openrouter/free)
        ↓
Copy labs/*_product_*.md → docs/<NAME>.md      (pilot: docs/SPEC.md IS the brief)
        ↓
"Please plan the <work>"  →  docs/PLAN_<NAME>.md  (5–6 phases, checkboxes each)
        ↓  (review plan)
"Please implement the plan for the <work>"
        ↓
Phase loop: build + tests  →  verify every checkbox  →  tick off  →
          update docs/STATUS.md  →  commit (pre-commit runs checks)
        ↓
Last phase done: npm run check  →  report results
        ↓
Next day (git checkout weekXdayY-start/end for reference; commit first;
         uv sync + npm install after switching; .env stays)
```

## Sharing your work

Use `guides/for_agents/AGENT_GIT_GUIDE.md`:

- Fork `ed-donner/undercover`; add remote `fork`; `origin` stays Ed's repo
- Self-contained contributions: new branch from `origin/main`, files under `community_contributions/<your_name>/`, clear notebook outputs, commit, `git push -u fork <branch>`, then "Compare & pull request" on GitHub (base `ed-donner/undercover` / `main`)
- PR limits: under 5 files, under 2,000 lines changed, nothing outside `community_contributions/`, no deletions, no API keys / `.env`, no emojis or LLM artifacts
- Bigger work: push your branch to your fork and PR a single Markdown write-up describing what you did and your takeaways, linking to the branch

## Safety reminders for Week 3 (AWS)
- AWS has no hard spending cap — you are responsible for charges. Use the `week3*free.ipynb` Render route if you don't want to pay.
- Run each lab's teardown at the end of the day; `uv run monitor.py` shows spend but does not replace CloudWatch budget alerts.
- Only create what the current day's lab/build requires; tear down at the end of Week 3 Day 5 (Lab 2).
- Deactivate the IAM user's access key when finished with AWS.
