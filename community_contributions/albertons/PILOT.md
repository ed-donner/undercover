# UnderCover Claims Pilot — Albertons

My implementation of the UnderCover insurance claims pilot, developed during Ed Donner's Forward Deployed Engineer course using GitHub Copilot.

## Implementation

- AI-powered claims processing with LangChain and OpenRouter.
- FastAPI backend and SQLite database.
- React and TypeScript dashboard with a custom dark-mode design.
- Human-in-the-loop approval for payouts over $1,000.
- Backend-enforced payout validation.
- Agent execution timelines, safe diagnostics and failure recovery.

## Verification

All 56 automated tests passed:

| Test suite | Passed | Coverage |
|---|---:|---:|
| Python | 44 | 98.31% |
| Dashboard | 8 | 92.71% |
| Playwright E2E | 4 | — |

Manual testing demonstrated claim approval, referral and human sign-off for high-value simulated payouts.

## Key takeaways

- Spec-driven development and measurable success criteria improve coding agent workflows.
- Business-critical rules must be enforced by the backend, not just by system prompts.
- Automated testing, observability and human review are essential when developing agentic applications.
- Successful software tests do not guarantee accurate AI decisions.

## Limitations

This is an educational pilot, not a production insurance system. Payments are simulated, authentication is not implemented, prompt-injection risks remain, test-network guards are not an OS-level sandbox, and AI decision accuracy has not yet been formally evaluated.

## Source code

[View my UnderCover implementation on GitHub](https://github.com/Albertons03/undercover/tree/week1day3-albertons)

Built as part of Ed Donner's FDE course.   
