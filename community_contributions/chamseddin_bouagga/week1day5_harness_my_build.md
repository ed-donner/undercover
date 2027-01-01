# Week 1 Day 5: my harness for the UnderCover Agent

This is my own version of the Week 1 Day 5 build. I took what my labs taught me about tokens and caching, built it into the product, ran it on real claims, and then fixed a problem that went deeper than I expected: who is allowed to work a claim.

All of the work is on my branch: [ChamsEddin98/undercover, `chamseddin-own-path`](https://github.com/ChamsEddin98/undercover/tree/chamseddin-own-path).

## The short version

| | |
|---|---|
| What I built | A queue agent that plans its run as a to-do list, and a fresh claim agent for each claim, both on LangChain's `create_agent` |
| What I did not use | Deep Agents: my Lab 2 showed I could get the same benefits from my own harness, with fewer tokens |
| Real run | 5 claims decided on their own in about 50 seconds, with 20 left waiting under the cap |
| Cache | 89% to 96% of the claim agent's prompt read from the provider's cache |
| Checks | 94 Python tests (99% coverage), 24 dashboard tests and 7 end-to-end tests, all passing |
| The decision I'm proudest of | A lease with a fencing token, so a slow worker can never overwrite a claim someone else took over |

## Where I started: what my labs told me

In Week 1 Day 5 Lab 2 I compared three ways to work the queue (my [PR #286](https://github.com/ed-donner/undercover/pull/286)). I chose **method B**: a fresh subagent for each claim, a system prompt that starts the same for every claim so the provider can cache it, tools that read one section of a document at a time, and a tool that gives facts calculated by code. Method C was a little cheaper in that run, but B keeps each claim clean and separate, and that mattered more to me for a product that decides money.

My rule from Week 1 Day 4 came along too: **code calculates, the model judges.** Dates, totals and limits come from code, and the model decides what they mean.

## What I built

```
  Queue agent  (plans the run as a to-do list, works up to 3 claims at once)
      │  work_claim: only the claim's id goes down, and a line from its record comes back
      ▼
  Claim agent  (fresh for every claim; 8 tools bound to that one claim)
      │  reads sections of the wording and the manual, gets facts from code
      ▼
  Backend      (owns every rule: states, the $1,000 limit, payments, leases)
      │  live events
      ▼
  Dashboard    (the to-do list ticking off live, the sections each claim read)
```

I built it in six phases, from a plan I reviewed and agreed first, working with my coding agent:

| Phase | What it added |
|---|---|
| 1 | Runs, the run's to-do list, and failed claims that go back in the queue, or to a handler after two failures |
| 2 | Looking things up: the numbered sections of the wording and the claims manual, the facts code calculates, and two sets of instructions |
| 3 | The claim agent: a cached system prompt, retries, and a limit of 20 model calls |
| 4 | The queue agent: the to-do list, the cap, and a check that sends it back for claims it missed |
| 5 | The dashboard: the run panel, the sections read, failures shown in red, and a "left for a handler" state |
| 6 | A real run on the default model, and the documents brought up to date |

## The decisions I made, and why

| Decision | Why I made it |
|---|---|
| My own harness, no Deep Agents | Lab 2 showed the same results with fewer tokens, and I wanted to understand every part |
| One fresh claim agent per claim | No claim can leak into another, and a failure stays inside one claim |
| A system prompt that is the same for every claim | The provider caches it, so most input tokens cost far less |
| Fixed providers (Alibaba, then DeepInfra, no fallback) | Each provider keeps its own cache, so moving between them throws the cache away |
| Sections read one at a time | The agent reads what it needs, and the claim page shows exactly what it read |
| Facts from code | The model is bad at date arithmetic and good at judgement, so each does its own job |
| The backend owns the rules | The agent can't pay over $1,000 even if it tries, because the backend refuses |
| Code writes the summary from the records | Text inside a claim can't steer the run or put anything false in what the handlers read |

## The real run

I capped the run at 5 claims and watched the dashboard:

```
start  →  3 claims in progress at the same time, 2 to do
end    →  5 of 5 done, summary written
          4 decided and paid, 1 approved at $3,750 waiting for a handler's sign-off
          total paid $1,429, and 20 claims still waiting, as the cap said
```

Each claim read four or five sections of the wording and the manual. The claim with the passport eaten by a giraffe found the manual's section on wild animals by itself.

## What the real run and the reviews caught

I like this part best, because each problem made the product better.

| What happened | What I changed |
|---|---|
| The agent marked an approval waiting for sign-off as "left for a handler", which means it failed | The instructions now say what each status means, and code sets the status, so the model can't change it |
| A review found that one run asking for the same claim twice could release the claim while the other call was still working on it | Only the call that started a claim may pay or release it |
| Two first requests to a new database could both try to create it | The database is created under a lock |
| A dashboard test failed at random | The tests wait for their own live connection, not one left over from an earlier test |
| A security review found that a claim agent's reply could carry a hidden instruction from the claim up to the queue agent | The queue agent now gets only a line built in code from the claim's record, such as `CLM-1001 \| decided \| decline \| $0.00`, and code writes the summary |
| The same review found that full error text was shown on the claim, with internal details | Full errors go to `logs/agent.log` on my computer, with secrets hidden; the claim shows only the error's type and a ref to the log line. When the course reaches monitoring, this log moves there |

## The decision I'm proudest of: who may work a claim

### The problem

The backend checked the state of a claim, but never **who** was asking:

```
Run A: start CLM-1001 ──── slow ─────────────────── decision accepted!
Run B:        new run → release CLM-1001 → start → work ─── decision refused
```

Run B thought run A was dead, but run A was only slow. Its late decision still got through. No money could be paid twice, but the record was a mess, and both runs paid for model calls.

### My options

I looked at three solutions, and I searched engineering blogs, official docs and forums before I chose:

| | Thread lock (the course's later solution) | **Lease + fencing token (my choice)** | Queue + timeout + idempotent writes |
|---|---|---|---|
| How it works | Only one run may be alive at a time | Each claim has one owner, with a token every write must carry | Workers take jobs from a queue; a job left too long becomes free again |
| A slow run that looks dead | Its late write gets through | Its late write is refused | Safe only if every write can be repeated safely |
| Several runs at once | No | Yes, one owner per claim | Yes, built for it |
| Effort for me now | Comes with the course | Medium | Medium to large |

### Why I chose the lease and the token

```
take claim  → owner gets token 17, lease of 120 s
agent works → "still alive" every 30 s → lease renewed
it dies     → lease runs out → a new run takes it with token 18
late write with token 17 → refused by the database
```

- **It is a known best practice.** Martin Kleppmann showed that a lock with a time limit alone is never safe, because a program can pause and lose its lease without knowing. His fix is the fencing token, checked on every write. etcd (behind Kubernetes) and Hazelcast build their locks this way.
- **It is safe even when the guess is wrong.** A lock guesses whether a run is dead. The token doesn't need to guess: an old token is simply refused.
- **The database does the check.** The token check and the renewal are one `UPDATE`, so even two requests a fraction of a second apart can't both win.
- **The model never sees the token.** Code adds it to every write, so a hidden instruction inside a claim can't steal it.

I tested it against a real backend as well as in the test suite: the heartbeat renewed the lease, a new run left a live claim alone, freed it once the lease ran out, and the slow worker's decision came back as `409: Lease 1 on CLM-1001 is no longer current`.

### How it fits the next lessons

- **Week 2 Day 5 and Week 3 Day 4** bring the course's thread lock: only one run at a time, and work silent for 5 minutes counts as dead. I'll build it when we get there, and it works well on top of my lease. The lock stops the normal case, and the token catches the rare case where a slow run is wrongly treated as dead.
- **Week 2 Day 3** resumes stopped claims instead of releasing them. With leases, resuming means taking over a claim whose lease ran out, with a new token.
- **When we scale** (Supabase and PostgreSQL in Week 2 Day 3, a swarm of 25 claim agents in Week 2 Day 4, AWS in Week 3), I'll come back to **queue + timeout + idempotent writes**, with PostgreSQL's `FOR UPDATE SKIP LOCKED` or AWS SQS. It is the standard design for many workers, and it works alongside the token: the queue hands out the work, and the token protects the writes.

For now I'm sticking with the lease and the token. It solves the problem fully today, and it doesn't box me in for what comes next.

The full report, with every source: [docs/reports/claim_ownership_decision.md](https://github.com/ChamsEddin98/undercover/blob/chamseddin-own-path/docs/reports/claim_ownership_decision.md)

## Still on my list

- **Images in the agent's Markdown.** A hidden instruction in a claim could make the agent write an image link that sends data to another site when a handler opens the page. I've decided on a Content Security Policy, so the browser loads images only from our own site. The run summary is already shown as plain text.

## What I'm taking away

1. **A real run teaches what tests can't.** A stub model only does what a test tells it; the real model found a mistake in my statuses.
2. **Locks guess, tokens check.** Anything that decides "that worker is dead" will one day be wrong, so the last write needs its own protection.
3. **Look for the best practice before you build.** My idea turned out to have a name and a long history, and reading about it made my version better.

## Sources

- [Martin Kleppmann: How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html)
- [etcd lock example with fencing tokens](https://pkg.go.dev/go.etcd.io/etcd/v3@v3.5.5/contrib/lock)
- [Hazelcast: Long live distributed locks](https://hazelcast.com/blog/long-live-distributed-locks/)
- [Prisma: Postgres already has SKIP LOCKED](https://www.prisma.io/blog/you-dont-need-a-job-queue-postgres-already-has-skip-locked)
- [DBOS: Postgres queues actually scale](https://dbos.dev/blog/making-postgres-queues-scale)
- [AWS SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html)
- [Temporal: Workflow ID and Run ID](https://docs.temporal.io/workflow-execution/workflowid-runid)
