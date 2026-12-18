# Karpathy guidelines for UnderCover's code standards

Four additions to `docs/CODE_STANDARDS.md` and `docs/PROCESS.md`, drawn from [Andrej Karpathy's observations](https://x.com/karpathy/status/2015883857489522876) on the mistakes coding agents make. Copy them into `docs/` at the start of a build day; Ed's branches carry his own versions of these files.

## Where the guidelines come from

- **January 2026:** Andrej Karpathy posted on X about how coding agents fail. They make wrong assumptions and run with them without asking. They overcomplicate code and bloat abstractions. They change or remove code they don't understand, even when it has nothing to do with the task. And they are very good at looping until they meet a clear goal: "Don't tell it what to do, give it success criteria and watch it go."
- **Afterwards:** Jiayuan Zhang ([forrestchang](https://github.com/forrestchang)) turned the post into four principles in a single `CLAUDE.md`: Think Before Coding, Simplicity First, Surgical Changes and Goal-Driven Execution. It's a community project under the MIT license, not Karpathy's own.
- **Since then:** the repo has been packaged as a Claude Code plugin, with a Cursor rule and a Chinese README.

Repo: https://github.com/forrestchang/andrej-karpathy-skills

To try it in Claude Code:

```
/plugin marketplace add forrestchang/andrej-karpathy-skills
/plugin install andrej-karpathy-skills@karpathy-skills
```

Then run `/andrej-karpathy-skills:karpathy-guidelines` in a session. The repo's README also shows how to add the guidelines to a project's `CLAUDE.md`, and how to use them in Cursor.

The author warns that the guidelines favour caution over speed, so use judgment on trivial changes. That suits UnderCover, where `docs/` already sets the pace: plan, review, then build.

## How the guidelines map onto Ed's docs

| Karpathy guideline | Already in Ed's docs | Gap |
|---|---|---|
| Think before coding: state assumptions, ask when unclear | Plan-then-review; "If a rule looks wrong, stop and ask" | Plans never have to state their assumptions or how they read unclear docs |
| Simplicity first | "Keep it simple"; "avoid overly defensive code" | "Keep it simple" doesn't name the usual over-building |
| Surgical changes | Nothing | No rule against touching code outside the task |
| Goal-driven execution | Verifiable success criteria, tests with every change, `npm run check` | Fixing a bug starts with a test that reproduces it |

## The additions

### `docs/CODE_STANDARDS.md`

Replace rule 1 with:

```
1. Keep it simple, do not overcomplicate: build only what's asked, with no speculative features, options or configuration, and no abstraction for code used once.
```

Add rule 7:

```
7. Keep changes surgical: touch only what the task needs and match the surrounding style. Don't refactor or reformat unrelated code; mention dead code rather than deleting it. Remove only what your own change left unused.
```

### `docs/PROCESS.md`

Under **Planning**, add:

```
- State the assumptions the plan makes. Where the docs allow more than one reading, say which you chose and why.
```

Under **Rules**, add:

```
- Fix a bug by first writing a test that reproduces it.
```

## Why these four

- **Rule 1** names what agents tend to over-build, so "simple" becomes something a reviewer can check. It brings the AGENTS.md rule "build only what the docs ask" down to the level of each change.
- **Rule 7** fills the biggest gap. The product grows across nine builds, so changes outside the task make diffs noisy and the plans harder to review.
- **Assumptions in the plan.** PROCESS.md says to implement every phase without stopping, so the agent can't stop mid-build to ask. Karpathy's "if uncertain, ask" has to happen in the plan, where the student reviews it.
- **A test before a bug fix** is the one part of goal-driven execution PROCESS.md doesn't spell out. It gives each fix a check that has to pass.

## Left out

- **"Ask when uncertain" during implementation.** It would conflict with the rule to implement without stopping; the assumptions in the plan cover it.
- **"If 200 lines could be 50, rewrite it."** It's too subjective to check, and the new rule 1 covers it.
- **Writing goals you can verify.** PROCESS.md already does this, more strictly.
