# Anton Kovachev's UnderCover labs

These are contributed versions of the course notebooks. They use the shared
repository data and product code; they are not a standalone copy of UnderCover.
Run cells in order and read each notebook's setup and teardown instructions.
The links to free labs inside the notebooks lead to the original course versions,
not equivalent contribution work.

## Setup

1. Follow the [course installation steps](../../setup/INSTRUCTIONS.md). This
   checkout requires Python 3.12 and uses the Node version in [`.nvmrc`](../../.nvmrc)
   for dashboard and deployment work.
2. From the repository root, run `uv sync`. Run `npm install` there as well for
   labs that build or seed the dashboard.
3. Open a notebook in VS Code and select the repository's `.venv` Jupyter kernel.
   The notebooks can run with the working directory at the repository root or
   this contribution folder. Terminal commands in the notebooks specify their
   own working directories.
4. Put the credentials needed for each lab in the repository-root `.env` file.
   Keep credentials and generated state out of Git. Model and cloud calls may
   incur charges; the free alternatives are linked in the notebooks.

The setup notebook explains creating an OpenRouter key. The notebooks that call
OpenRouter use `OPENROUTER_API_KEY`; most call paid models. `MODEL_NAME` can
configure the product but does not override every model hardcoded in these labs.
Week 1 Day 4's Cerebras cells additionally use `CEREBRAS_API_KEY`.

Week 2 Days 1, 2, 4 and 5 use Langfuse for the experiment and tracing cells.
Their setup is in [Week 2 Day 1](./week2day1.ipynb); add
`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` to `.env`.
The Supabase labs use a project and `DATABASE_URL`; follow the session-pooler
instructions in [Week 2 Day 3](./week2day3.ipynb). Day 5's handler sign-in
checks also use `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`
and `HANDLER_PASSWORD`.

## Notebooks

| Notebook | Additional requirements and effects |
|---|---|
| [Week 1 Day 2](./week1day2.ipynb) | OpenRouter; shared claims and policy data. |
| [Week 1 Day 4](./week1day4.ipynb) | OpenRouter; Ollama and disk space for local-model cells; Cerebras key for its cells. |
| [Week 1 Day 4 CPU](./week1day4cpu.ipynb) | OpenRouter and Ollama; downloads smaller local models. |
| [Week 1 Day 5 Lab 2](./week1day5_lab2.ipynb) | OpenRouter; creates two local claims desks. |
| [Week 2 Day 1](./week2day1.ipynb) | OpenRouter and Langfuse. |
| [Week 2 Day 2](./week2day2.ipynb) | OpenRouter, Langfuse and `uvx`; may download the Qdrant MCP server, Python 3.12.12 and an embedding model, and creates local memory and customer profiles. |
| [Week 2 Day 3](./week2day3.ipynb) | OpenRouter and Supabase `DATABASE_URL`; creates lab checkpoint tables. |
| [Week 2 Day 4](./week2day4.ipynb) | OpenRouter, Langfuse and Supabase `DATABASE_URL`; creates lab checkpoint tables. |
| [Week 2 Day 5](./week2day5.ipynb) | OpenRouter and Langfuse; the product setup and sign-in cells need Supabase handler accounts and the sign-in variables above. |
| [Week 3 Day 1](./week3day1.ipynb) | AWS account, AWS CLI and configured IAM credentials; reads the course policy from root `labs/`. |
| [Week 3 Day 2 Lab 1](./week3day2_lab1.ipynb) | OpenRouter; reads the shared security claim and policy data. |
| [Week 3 Day 2 Lab 2](./week3day2_lab2.ipynb) | AWS, Supabase, `UNDERCOVER_API_KEY` and the Secure product build; deploys the app and Gateway. |
| [Week 3 Day 3](./week3day3.ipynb) | AWS, OpenRouter, Supabase and the Context build; deploys context and customer memory and can reseed the database. |
| [Week 3 Day 4 Lab 1](./week3day4_lab1.ipynb) | AWS, OpenRouter, Supabase and the AgentCore CLI; creates example Runtime deployments. |
| [Week 3 Day 4 Lab 2](./week3day4_lab2.ipynb) | Day 4 Lab 1's setup and the Runtime build; deploys the product and can reseed the database. |
| [Week 3 Day 5 Lab 1](./week3day5_lab1.ipynb) | Day 4's setup and the Copilot build; deploys the product and memory and can reseed the database. |
| [Week 3 Day 5 Lab 2](./week3day5_lab2.ipynb) | Day 5 Lab 1's setup; removes cloud resources. Review the account, region and each teardown cell before running it. |

For the Week 3 product labs, configure AWS credentials and `AWS_REGION` as in
Day 1. The deployment cells also use `DATABASE_URL`,
`NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` and
`UNDERCOVER_API_KEY`; see each notebook for additional variables. Day 5 uses
`SUPABASE_URL` when set, which must identify the same project as
`NEXT_PUBLIC_SUPABASE_URL`. SageMaker memory can additionally use
`TEI_IMAGE_URI` and `MODEL_REVISION`.

Day 4 Lab 1 specifies the AgentCore CLI version and explains how to move the
staged `runtime/` and `agentcore/` folders from `setup/setup_week3day4/` to the
repository root. These staged files are not a complete product build.

## Files and state

The notebooks read business inputs from the root [data folder](../../data/).
The one local input is [short policy wording](./data/policy_wording_short.md),
which must be included in Git for a clean checkout. The payout tool and
[memory helper](./week3day3_memory.py) are in this contribution. The latter uses
the product's `agent.memory` module but keeps customer and Copilot ownership
state in root `labs/.week3day3_memory.json` and
`labs/.week3day5_copilot_memory.json`; it does not migrate state.

See the [data and state guide](./data/README.md) for generated profile and desk
locations, reset safeguards, state conflicts and the exact Week 3 preflight
files. Inspect existing files before enabling a reset or resolving a conflict.
The short wording and `week3_lab_paths.py` are currently untracked and need to
be added for a clean checkout; do not commit generated state or credentials.

The current checkout is missing some Secure, Context, Runtime and Copilot product
modules. The affected Week 3 notebooks stop at preflight until a matching product
build is present at the repository root. Do not copy individual staged files as
a substitute for that build.

AWS resources can keep billing after a cell finishes. Review and run the
appropriate notebook teardown when finished. From the repository root,
`uv run monitor.py` shows course spend and creates its budgets on first use;
the AWS billing console is the official source.

## Offline checks

From the repository root, run:

```text
uv run --no-sync pytest community_contributions/anton_kovachev/tests/test_lab_generated_files.py community_contributions/anton_kovachev/tests/test_week3_lab_paths.py --no-cov -q
```

These checks use stubs and temporary files. They do not prove that the external
services, cloud deployments or real-model calls work.
