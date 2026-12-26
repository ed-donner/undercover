# Review of the Agent code after the Harness Implementation

This product is evolving from a pilot towards being a production-ready version, and there are some coding issues and shortcuts that are unacceptable.

This is from reviewing the agent implementation:

1. In the agent implementation, there are more than 20 hard coded URL strings across `AgentRunner.cs`, `QueueAgent.cs` and `ClaimAgent.cs`. There is no single way to call the backend: some calls throw on failure, some turn the response into text for the model, and some ignore the status completely. It's very ugly indeed - this is unfit for a PR. Look at the way a raw `HttpClient` is passed from `AgentRunner` to `QueueAgent` to `ClaimAgent` so that each can make its own API calls - this is truly terrible. How did this pass a review?
2. The way the code is organized into classes is not OK. `AgentRunner`, `QueueAgent` and `ClaimAgent` each mix API calls, orchestration and business rules, and each declares its own private records for the same backend responses. There should (obviously) be a typed API client, such as `UnderCoverApiClient`, with all calls to the backend API, their request and response records, and the base URL in one place.
3. The harness is spread out and mixed with UnderCover domain specifics. The agent harness and the tools should be cleanly separated from the business logic and easy to understand. Tools should be in one place. The harness should be in its own file or folder, like `Harness/`, not spread across `AgentRunner.cs`, `QueueAgent.cs`, `ClaimAgent.cs` and `AgentChat.cs`. The `ClaimAgent.CreateTools` and `AgentRunner.RunQueueAsync` methods are unwieldy, and the tools are local functions that capture their state from the enclosing method. `Microsoft.Extensions.AI` has a built-in way to pass state: give `ChatClientBuilder.Build(services)` an `IServiceProvider` that holds a `RunContext`, with tools taking an `IServiceProvider` parameter, which is filled in when the tool is called and left out of the schema the model sees. With that, all the tools sit together in a `Tools/` folder as ordinary methods.
4. Both instructions (`backend/Content/claim_instructions.md` and `backend/Content/queue_instructions.md`) are long, step-by-step, prescriptive scripts. This is not a good approach for agentic AI. An agent should have a goal, not a series of fixed workflow steps, otherwise we would just write code instead.

Please follow these steps:
- Confirm that these issues exist, and determine how this was allowed to happen
- Fix the issues
- Investigate whether similar issues exist in the backend and dashboard code. I want clean, idiomatic C# and TypeScript code, suitable for a PR. The agent implementation does not pass a simple review.
- Retest after fixing, with `npm run check`.
- Update PROCESS.md and CODE_STANDARDS.md and STATUS.md so that this never repeats, and let me know how you did that.