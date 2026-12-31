# Pilot: migrating the UnderCover claims pilot from Python to .NET

Ahmed Elhawary, Week 1 Day 3. Contact: [Ahmad.hwry@gmail.com](mailto:Ahmad.hwry@gmail.com)

- .NET repo: https://github.com/AhmedHawary1986/MyUnderCover
- Plan: [PLAN.md](PLAN.md)

**At a glance:** .NET (ASP.NET Core) backend on **Microsoft SQL Server** instead of SQLite, and an agent built on the **OpenAI .NET library** with `Microsoft.Extensions.AI` instead of LangChain.

This document explains how I took the claims pilot described in `docs/SPEC.md` and built it on .NET instead of the course's Python stack, and why the agent uses the official **OpenAI .NET library** (behind `Microsoft.Extensions.AI`) instead of **LangChain**. The phase-by-phase build is in [PLAN.md](PLAN.md); this file is the "why and how" behind it.

## 1. Starting point

The reference repo ships a hello-world skeleton (`docs/STATUS.md`) on this stack (`docs/TECH_STACK.md`):

| Part | Python reference |
|---|---|
| `backend/` | FastAPI + SQLite, one route `GET /api/health` |
| `agent/` | LangChain `create_agent` with `ChatOpenAI` pointed at OpenRouter, one tool `check_backend` |
| `dashboard/` | React + Vite + TypeScript |
| `e2e/` | Playwright |
| Tooling | Python 3.12 with uv, ruff, pyright, pytest (80% coverage), lefthook pre-commit |

The spec itself is technology neutral: a queue of 25 claims, an agent that approves / declines / refers each one with a payout and a two or three sentence reason, a dashboard that shows the work as it happens, and a hard rule that **payouts over $1,000 wait for a handler's sign-off, enforced by the system, not by the agent**. That made a straight port possible: the business rules move as they are, only the platform changes.

## 2. Technology mapping

| Concern | Python (reference) | .NET (this pilot) |
|---|---|---|
| Runtime | Python 3.12, uv | .NET (current LTS), `dotnet` CLI, solution file |
| Web API | FastAPI | ASP.NET Core Minimal APIs |
| API contract | `operation_id` + docstring | `.WithName("GetClaim")` + `.WithSummary(...)`, built-in OpenAPI at `/openapi/v1.json` |
| Database | SQLite | SQL Server (LocalDB for dev) |
| Data access | (none yet / SQLAlchemy in later weeks) | EF Core, migrations, JSON columns for items, documents, trip, previous claims |
| Config / secrets | `python-dotenv` | `.env` loaded at startup into `IConfiguration` / environment |
| HTTP client | `httpx` | `HttpClient` via `IHttpClientFactory` |
| LLM client | `langchain_openai.ChatOpenAI` | `OpenAI` NuGet package (`OpenAI.Chat.ChatClient`) |
| Agent loop | `langchain.agents.create_agent` (LangGraph) | `Microsoft.Extensions.AI` `IChatClient` + `UseFunctionInvocation()` |
| Tools | `@tool` decorated functions | `AIFunctionFactory.Create(...)` over typed C# methods |
| Stub model in tests | `GenericFakeChatModel` | A scripted `IChatClient` stub |
| Unit tests | pytest + pytest-cov | xUnit + coverlet (80% threshold enforced) |
| Lint / format | ruff, pyright | `dotnet format`, nullable reference types, analyzers as errors |
| Dashboard, E2E | React/Vite/TS, Playwright | **unchanged** |

The dashboard and the Playwright tests are deliberately not migrated: they talk to the backend only through HTTP, so swapping FastAPI for ASP.NET Core is invisible to them as long as the routes and JSON shapes stay the same.

## 3. How the migration was done

### 3.1 Keep the contract, change the implementation

The single most useful decision was to treat the **HTTP API as the contract** between the three parts. The agent and the dashboard never touch the database; they call the backend. So the migration order was:

1. **Backend first.** Re-create every route with the same path, verb, `operationId` and JSON shape (see the operation tables in PLAN.md, phases 2 and 3). A test reads `/openapi/v1.json` and checks every operation has an `operationId`, a summary and no optional parameters, which is the same rule the Python skeleton enforced through FastAPI.
2. **Agent second.** Port the agent against the now-stable API.
3. **Dashboard last.** Point the existing React app at the new backend; only the typed API client needed updating.

### 3.2 Backend: FastAPI → ASP.NET Core

FastAPI:

```python
@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}
```

ASP.NET Core Minimal API:

```csharp
app.MapGet("/api/claims/{claimId}", async (string claimId, ClaimsDb db) =>
        await db.Claims.FindAsync(claimId) is { } claim
            ? Results.Ok(ClaimDto.From(claim))
            : Results.NotFound())
   .WithName("GetClaim")
   .WithSummary("Get one claim in full, with its decision, steps and payment.");
```

The business rules that the Python version would have put in route handlers live in a small domain service, so the $1,000 sign-off rule is enforced in exactly one place:

```csharp
if (claim.Status == ClaimStatus.AwaitingSignOff)
    return Results.Conflict(new { reason = $"Payment of {amount:C} needs a handler's sign-off" });
```

A 409 with a readable `reason` matters for the agent: the refusal is fed back to the model as text, so it can explain what happened instead of crashing.

### 3.3 Data: SQLite → Microsoft SQL Server with EF Core

The Python reference stores its data in **SQLite**, a single file next to the code. This pilot uses **Microsoft SQL Server** instead: SQL Server LocalDB on the developer machine, and the same engine (SQL Server or Azure SQL) in a real deployment.

| | SQLite (Python reference) | Microsoft SQL Server (this pilot) |
|---|---|---|
| Hosting | A file in the repo folder | A database server (LocalDB for dev, SQL Server / Azure SQL beyond) |
| Concurrency | One writer at a time; cross-thread issues under parallel tool calls | Built for many concurrent connections and transactions |
| Access from .NET | Possible, but not the usual choice | First-class EF Core provider `Microsoft.EntityFrameworkCore.SqlServer` |
| Schema changes | Ad hoc | EF Core migrations (`dotnet ef migrations add`, `dotnet ef database update`) |
| JSON data | Stored as text | Native JSON columns, queryable through EF Core |
| Integrity rules | Basic | Unique index enforces one payment per claim, alongside the API check |
| Tooling | sqlite3 CLI | SSMS, Azure Data Studio, `sqllocaldb` |

Why it was worth switching:

- **It is the default database for .NET.** EF Core and SQL Server are the pairing most .NET teams already run in production, so the pilot looks like the system it would become.
- **Concurrency.** The agent can call several tools in parallel, and the dashboard polls every two seconds while the agent writes steps. SQL Server handles concurrent readers and writers without the cross-thread problems SQLite can hit.
- **The payment rule is also a database rule.** A unique index on the payment's claim id means a second payment fails even if two requests race past the API check.
- **Tests use the real engine.** Each test class creates and drops its own `UnderCover_Test_*` database, so tests cover the actual SQL Server provider, JSON columns and constraints, not an in-memory stand-in.

The connection string is in `.env`, for example:

```text
ConnectionStrings__UnderCover=Server=(localdb)\MSSQLLocalDB;Database=UnderCover;Trusted_Connection=True;TrustServerCertificate=True
```

To reset the database and work the queue again: `dotnet ef database drop --project backend --force`, then start the backend, which migrates and seeds it.

How the data gets in:

- The `data/` folder is copied unchanged from the reference project.
- A seeder applies migrations and loads `claims.json`, `policies.json`, `customers.json`, `plans.json`, `handlers.json` and `company.json` only when the database is empty.
- The seeder has an explicit file list and never opens `data/evals/`, `data/security/`, `claims_manual.md` or `knowledge.json`. A test reads that list, so the answer key can never leak to the agent.
- Nested data (claim items, documents, trip, previous claims) is stored as **EF Core JSON columns** rather than normalised tables, which keeps the shape identical to the source JSON.
- Tests create and drop a uniquely named SQL Server database per test class, so they run against the real provider (including JSON columns), not an in-memory fake.

### 3.4 Agent: LangChain → OpenAI .NET + Microsoft.Extensions.AI

This is the part with a real design choice; section 4 explains why. The shape of the agent stays the same as the Python one: **one entry point that takes a claim id and a thread id**, tools that are thin wrappers over the backend API, instructions fetched from the API.

| Python | .NET |
|---|---|
| `run(claim_id, thread_id, llm=None)` | `ClaimAgent.RunAsync(claimId, threadId)` with `IChatClient` injected |
| `model()` reads `MODEL_NAME`, default `openai/gpt-6-luna`, reasoning `low` | Same rule in a `ModelFactory`, same defaults |
| `check_backend` tool | `get_claim`, `get_policy`, `get_claim_history`, `record_decision`, `pay_claim` |
| LangGraph `thread_id` config | `threadId` sent to `StartClaim`, `RecordStep` and `RecordDecision`, so the dashboard groups each run's steps |

## 4. Why the OpenAI library instead of LangChain

### 4.1 LangChain is a Python-first framework

LangChain's mature, maintained implementation is Python (and JS). There is no first-party LangChain for .NET; community ports lag behind and do not include LangGraph, which is what `create_agent` actually runs on. Pulling one in would mean depending on an unofficial library for the most important component of the pilot.

### 4.2 What the agent actually needs is small

Looking at what `create_agent` does for this pilot, it comes down to four things:

1. Call a chat model through an OpenAI-compatible endpoint (OpenRouter).
2. Describe tools to the model as JSON schemas.
3. Loop: when the model asks for a tool, run it, send the result back, repeat until it answers.
4. Let tests swap the real model for a scripted one.

The .NET ecosystem covers all four with **official, Microsoft/OpenAI-maintained** packages:

| Need | Package | Maintained by |
|---|---|---|
| OpenAI-compatible chat API (works with OpenRouter by changing the endpoint) | `OpenAI` | OpenAI, in partnership with Microsoft |
| A provider-neutral `IChatClient`, tool schemas from C# methods, automatic tool-calling loop, middleware | `Microsoft.Extensions.AI` | Microsoft (.NET team) |
| Adapter from `OpenAI.Chat.ChatClient` to `IChatClient` | `Microsoft.Extensions.AI.OpenAI` | Microsoft |

### 4.3 It fits the .NET way of building apps

- **Dependency injection.** `IChatClient` is registered in the same `IServiceCollection` as `HttpClient` and configuration, exactly like any other ASP.NET Core / Generic Host service.
- **Middleware pipeline.** `ChatClientBuilder` composes behaviours the same way ASP.NET Core composes HTTP middleware: function invocation, logging, OpenTelemetry, caching, each a `.UseX()` call.
- **Strong typing.** Tools are ordinary C# methods with typed parameters and `[Description]` attributes; the JSON schema the model sees is generated from the signature, and the compiler catches mismatches that LangChain only finds at run time.
- **Provider neutral.** The agent depends on `IChatClient`, not on OpenAI. Switching from OpenRouter to Azure OpenAI, Ollama or another provider is a one-line change in the composition root.
- **Fewer moving parts.** No graph runtime, no checkpointer, no prompt templating layer. The pilot's state (steps, decision, payment) already lives in the backend, which is the source of truth anyway.

### 4.4 What we give up, and how it is covered

| LangChain / LangGraph feature | Do we need it for the pilot? | .NET answer |
|---|---|---|
| Built-in agent loop | Yes | `FunctionInvokingChatClient` (`UseFunctionInvocation()`) |
| Checkpointed thread memory | No: one claim is worked in one run | The conversation is a `List<ChatMessage>` for the run; history and steps persist in the backend |
| Callbacks to trace tool calls | Yes, for the dashboard timeline | A custom `FunctionInvoker` posts each call and result to `RecordStep` |
| Fake chat model for tests | Yes | A small scripted `IChatClient` stub |
| Multi-agent graphs, RAG chains | Not in this pilot | Can be added later (e.g. Microsoft Agent Framework / Semantic Kernel build on the same `IChatClient`) |

## 5. The agent in code

### 5.1 Python (reference)

```python
def model() -> ChatOpenAI:
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )

agent = create_agent(model(), tools=[check_backend], system_prompt=SYSTEM_PROMPT)
result = agent.invoke(
    {"messages": [{"role": "user", "content": f"Claim {claim_id}"}]},
    config={"configurable": {"thread_id": thread_id}},
)
```

### 5.2 .NET: creating the client with the OpenAI library

```csharp
using System.ClientModel;
using Microsoft.Extensions.AI;
using OpenAI;

const string DefaultModel = "openai/gpt-6-luna";
var modelName = Environment.GetEnvironmentVariable("MODEL_NAME") ?? DefaultModel;

var openAi = new OpenAIClient(
    new ApiKeyCredential(Environment.GetEnvironmentVariable("OPENROUTER_API_KEY")!),
    new OpenAIClientOptions { Endpoint = new Uri("https://openrouter.ai/api/v1") });

IChatClient chatClient = openAi
    .GetChatClient(modelName)       // OpenAI .NET SDK
    .AsIChatClient()                // Microsoft.Extensions.AI.OpenAI adapter
    .AsBuilder()
    .UseFunctionInvocation(configure: f => f.FunctionInvoker = recorder.InvokeAsync)
    .Build();
```

OpenRouter speaks the OpenAI Chat Completions protocol, so the only OpenRouter-specific line is the `Endpoint`. Reasoning effort is set per request (low by default, as in the Python version); the request options are typed by the OpenAI SDK, so an invalid value is a compile error.

### 5.3 .NET: tools from typed methods

```csharp
public sealed class ClaimTools(UnderCoverApi api)
{
    [Description("Get a claim in full: story, items, documents and status.")]
    public Task<string> GetClaim(string claimId) => api.GetClaimAsync(claimId);

    [Description("Pay an approved claim. The amount must equal the approved payout.")]
    public Task<string> PayClaim(string claimId, decimal amount) => api.PayClaimAsync(claimId, amount);
    // get_policy, get_claim_history, record_decision ...
}

IList<AITool> tools =
[
    AIFunctionFactory.Create(claimTools.GetClaim, "get_claim"),
    AIFunctionFactory.Create(claimTools.PayClaim, "pay_claim"),
    // ...
];
```

`AIFunctionFactory` turns each method signature into the JSON schema the model sees, which is what LangChain's `@tool` decorator did from the Python type hints and docstring.

### 5.4 .NET: the run

```csharp
public async Task<string> RunAsync(string claimId, string threadId, CancellationToken ct = default)
{
    await api.StartClaimAsync(claimId, threadId, ct);
    var instructions = await api.GetAgentInstructionsAsync(ct);
    var wording = await api.GetPolicyWordingAsync(ct);

    List<ChatMessage> messages =
    [
        new(ChatRole.System, $"{instructions}\n\n# Policy wording\n\n{wording}"),
        new(ChatRole.User, $"Claim {claimId}"),
    ];

    var response = await chatClient.GetResponseAsync(messages, new ChatOptions { Tools = tools }, ct);
    return response.Text;
}
```

`UseFunctionInvocation()` runs the tool loop that `create_agent` ran in Python: model asks for `get_claim`, the tool runs, the result goes back, and so on until `record_decision` and `pay_claim` are done and the model gives its final answer.

### 5.5 Recording steps for the dashboard

Instead of LangChain callbacks, the function-invocation middleware has a hook. Every tool call and its result are posted to the backend as steps, so the dashboard timeline updates while the agent works and the model never has to "remember" to report:

```csharp
public async ValueTask<object?> InvokeAsync(FunctionInvocationContext ctx, CancellationToken ct)
{
    await api.RecordStepAsync(claimId, threadId, "tool_call", $"{ctx.Function.Name}({ctx.Arguments})", ct);
    var result = await ctx.Function.InvokeAsync(ctx.Arguments, ct);
    await api.RecordStepAsync(claimId, threadId, "tool_result", result?.ToString() ?? "", ct);
    return result;
}
```

A 409 from `PayClaim` (for example a $1,450.00 payout waiting for sign-off) is returned to the model as the backend's reason text, not thrown, so the agent reports it and the run ends cleanly.

### 5.6 Testing without a live model

Python used `GenericFakeChatModel` with scripted `AIMessage`s. In .NET the stub is a tiny `IChatClient` that returns scripted responses, including `FunctionCallContent` to make the loop call a tool:

```csharp
sealed class ScriptedChatClient(params ChatResponse[] replies) : IChatClient
{
    private readonly Queue<ChatResponse> _replies = new(replies);
    public List<IList<ChatMessage>> Calls { get; } = [];

    public Task<ChatResponse> GetResponseAsync(IEnumerable<ChatMessage> messages,
        ChatOptions? options = null, CancellationToken ct = default)
    {
        Calls.Add(messages.ToList());
        return Task.FromResult(_replies.Dequeue());
    }
    // GetStreamingResponseAsync / GetService / Dispose: not used by the agent
}
```

Combined with a stub `HttpMessageHandler` for the backend, tests verify that the agent starts the claim, sends the instructions and wording, records each tool call as a step, pays an approved payout, and passes a 409 back to the model, without any network call to a model, as `docs/PROCESS.md` requires.

## 6. Running it

```bash
dotnet run --project backend                # API on SQL Server LocalDB, seeds on first start
dotnet run --project agent                  # works every waiting claim in queue order
dotnet run --project agent -- CLM-1001      # works one claim
npm run dev                                 # backend and the React dashboard together
npm run check                               # dotnet format, build, tests with 80% coverage, dashboard checks, Playwright
```

Configuration lives in `.env` at the repo root: `OPENROUTER_API_KEY`, optional `MODEL_NAME`, and the SQL Server connection string.

## 7. Lessons learned

- **Port the contract, not the code.** Because the agent and the dashboard only ever spoke HTTP, the backend could change language and database without the other two noticing.
- **Put the rules in the backend.** The $1,000 sign-off rule is enforced by the API, so it holds whatever framework or model drives the agent.
- **A framework is optional for a single agent.** For one agent with five tools, an official SDK plus a tool-calling loop is simpler to read, test and debug than a general agent framework, and it is the idiomatic choice on .NET.
- **Depend on the abstraction.** Coding the agent against `IChatClient` instead of the OpenAI types keeps the provider swappable and the tests trivial.

## 8. Open items

- Live smoke runs against OpenRouter (`dotnet run --project agent -- CLM-1001`, and the full queue on a fresh database) are still to be ticked off in PLAN.md.
- Scoring the agent against `data/evals/` waits for a later brief.
- If evaluation shows payout arithmetic errors, add a calculator tool (PLAN.md, assumption 4).

## Contact

Questions or feedback about the .NET version: Ahmed Elhawary, [Ahmad.hwry@gmail.com](mailto:Ahmad.hwry@gmail.com).

Source code: [github.com/AhmedHawary1986/MyUnderCover](https://github.com/AhmedHawary1986/MyUnderCover)
