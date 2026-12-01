"""The UnderCover backend."""

import json
import sqlite3
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import claim_agent, queue_agent
from backend import documents, exchange, scoring
from backend.db import DATA, connect, now, read_data, reset, start_up

COMPANY = read_data("company.json")
INSTRUCTIONS = Path(__file__).resolve().parent / "instructions"
MAX_FAILURES = 2
REPEAT_CLAIM_EARLIER = COMPANY["repeat_claim_review"]["claims"] - 1


def cents(amount: float) -> int:
    """Convert dollars to whole cents, so money is compared exactly."""
    return round(amount * 100)


def money(amount_cents: int) -> str:
    """Format cents as dollars, such as $1,250.00."""
    return f"${amount_cents / 100:,.2f}"


APPROVAL_LIMIT_CENTS = cents(COMPANY["payout_approval_limit"])


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Prepare the database when the backend starts."""
    with connect() as db:
        start_up(db)
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


def dollars(cents: int) -> float:
    """Convert whole cents to dollars."""
    return cents / 100


def find(db: sqlite3.Connection, table: str, key: str, value: str) -> dict[str, Any]:
    """Return one record's data by id, or raise a 404."""
    row = db.execute(
        f"SELECT data FROM {table} WHERE {key} = ?",  # noqa: S608 - names are constants
        (value,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No record {value}")
    return json.loads(row["data"])


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict[str, Any]]:
    """List the claims queue with where each claim stands."""
    with connect() as db:
        rows = db.execute(
            """SELECT c.claim_id, c.status, c.data, cu.data AS customer,
                      d.decision, d.payout_cents, p.claim_id AS paid,
                      (SELECT COUNT(*) FROM failures f
                        WHERE f.claim_id = c.claim_id) AS failures
               FROM claims c
               JOIN customers cu
                 ON cu.customer_id = json_extract(c.data, '$.customer_id')
               LEFT JOIN decisions d ON d.claim_id = c.claim_id
               LEFT JOIN payments p ON p.claim_id = c.claim_id
               ORDER BY c.claim_id"""
        ).fetchall()
    claims = []
    for row in rows:
        claim = json.loads(row["data"])
        claims.append(
            {
                "claim_id": row["claim_id"],
                "customer_name": json.loads(row["customer"])["name"],
                "claim_type": claim["claim_type"],
                "summary": claim["summary"],
                "amount_claimed": claim["amount_claimed"],
                "submitted_on": claim["submitted_on"],
                "status": row["status"],
                "decision": row["decision"],
                "payout": None
                if row["payout_cents"] is None
                else dollars(row["payout_cents"]),
                "paid": row["paid"] is not None,
                "failures": row["failures"],
            }
        )
    return claims


def failure_count(db: sqlite3.Connection, claim_id: str) -> int:
    """Count the agent's failed attempts at a claim."""
    return db.execute(
        "SELECT COUNT(*) FROM failures WHERE claim_id = ?", (claim_id,)
    ).fetchone()[0]


def claim_detail(db: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Return a claim with its state, decision, payment and sign-off."""
    row = db.execute(
        "SELECT status, data FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    decision = db.execute(
        "SELECT * FROM decisions WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    payment = db.execute(
        "SELECT * FROM payments WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    sign_off = db.execute(
        "SELECT * FROM sign_offs WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    reads = db.execute(
        "SELECT thread_id, section_id, read_at FROM reads"
        " WHERE claim_id = ? ORDER BY read_id",
        (claim_id,),
    ).fetchall()
    sections = documents.index()
    return json.loads(row["data"]) | {
        "status": row["status"],
        "failures": failure_count(db, claim_id),
        "sections_read": [
            dict(read)
            | {
                "document": sections[read["section_id"]].document,
                "title": sections[read["section_id"]].title,
            }
            for read in reads
        ],
        "decision": None
        if decision is None
        else {
            "decision": decision["decision"],
            "payout": dollars(decision["payout_cents"]),
            "calculation": decision["calculation"],
            "reason": decision["reason"],
            "policy_section": decision["policy_section"],
            "decided_at": decision["decided_at"],
        },
        "payment": None
        if payment is None
        else {
            "amount": dollars(payment["amount_cents"]),
            "paid_at": payment["paid_at"],
        },
        "sign_off": None
        if sign_off is None
        else {"handler_id": sign_off["handler_id"], "signed_at": sign_off["signed_at"]},
    }


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> dict[str, Any]:
    """Get one claim in full, with its decision, payment and sign-off."""
    with connect() as db:
        return claim_detail(db, claim_id)


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> dict[str, Any]:
    """Get a policy with its plan's limits and deductible and its add-ons."""
    with connect() as db:
        policy = find(db, "policies", "policy_id", policy_id)
        plan = find(db, "plans", "plan", policy["plan"])
        add_ons = [find(db, "add_ons", "add_on", a) for a in policy["add_ons"]]
    return policy | {"plan_details": plan, "add_on_details": add_ons}


@app.get("/api/customers/{customer_id}", operation_id="get_customer")
def get_customer(customer_id: str) -> dict[str, Any]:
    """Get a customer's contact details and claim history."""
    with connect() as db:
        return find(db, "customers", "customer_id", customer_id)


@app.get("/api/customers/{customer_id}/history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> dict[str, Any]:
    """Get a customer's earlier claims, without their contact details."""
    with connect() as db:
        customer = find(db, "customers", "customer_id", customer_id)
    return {
        "customer_id": customer_id,
        "customer_since": customer["customer_since"],
        "previous_claims": customer["previous_claims"],
    }


@app.get("/api/policy-wording", operation_id="get_policy_wording")
def get_policy_wording() -> dict[str, str]:
    """Get the policy wording, the contract with the customer."""
    return {
        "version": COMPANY["policy_wording_version"],
        "text": (DATA / "policy_wording.md").read_text(encoding="utf-8"),
    }


def earlier_claims_in_12_months(
    history: list[dict[str, Any]], submitted_on: str
) -> list[str]:
    """Return the earlier claims filed in the 12 months before a claim was filed."""
    filed = date.fromisoformat(submitted_on)
    return [
        claim["claim_id"]
        for claim in history
        if filed - timedelta(days=365) <= date.fromisoformat(claim["filed_on"]) <= filed
    ]


@app.get("/api/claims/{claim_id}/file", operation_id="get_claim_file")
def get_claim_file(claim_id: str) -> dict[str, Any]:
    """Get everything needed to start on a claim, with the sections it likely needs."""
    with connect() as db:
        claim = find(db, "claims", "claim_id", claim_id)
    policy = get_policy(claim["policy_id"])
    history = get_claim_history(claim["customer_id"])
    earlier = earlier_claims_in_12_months(
        history["previous_claims"], claim["submitted_on"]
    )
    days_to_file = (
        date.fromisoformat(claim["submitted_on"])
        - date.fromisoformat(claim["incident_date"])
    ).days
    suggested = documents.suggest(
        claim["claim_type"],
        [add_on["name"] for add_on in policy["add_on_details"]],
        repeat_claim=len(earlier) >= REPEAT_CLAIM_EARLIER,
    )
    return {
        "claim": claim,
        "policy": policy,
        "history": history,
        "facts": {
            "days_from_incident_to_filing": days_to_file,
            "filing_window_days": COMPANY["claim_filing_window_days"],
            "earlier_claims_filed_in_the_12_months_before": earlier,
        },
        "suggested_sections": suggested,
        "contents": documents.contents(suggested),
    }


@app.get("/api/sections", operation_id="list_sections")
def list_sections() -> list[dict[str, str]]:
    """List every section of the policy wording and the claims manual, in full."""
    return [
        {
            "section_id": s.section_id,
            "document": s.document,
            "title": s.title,
            "text": s.text,
        }
        for s in documents.index().values()
    ]


@app.get("/api/goods-types", operation_id="list_goods_types")
def list_goods_types() -> dict[str, list[dict[str, str]]]:
    """List the goods types and families that items and sections are marked with."""
    register = read_data("goods_types.json")
    return {"families": register["families"], "types": register["types"]}


class SectionRequest(BaseModel):
    """The sections of the wording or the manual the agent wants to read."""

    thread_id: str
    section_ids: list[str]


@app.post("/api/claims/{claim_id}/sections", operation_id="read_sections")
def read_sections(claim_id: str, request: SectionRequest) -> dict[str, Any]:
    """Read sections of the policy wording or the claims manual for a claim."""
    sections = documents.index()
    unknown = [s for s in request.section_ids if s not in sections]
    if unknown:
        raise HTTPException(404, f"No section {', '.join(unknown)}")
    with connect() as db:
        claim_detail(db, claim_id)
        db.executemany(
            "INSERT INTO reads (claim_id, thread_id, section_id, read_at)"
            " VALUES (?, ?, ?, ?)",
            [(claim_id, request.thread_id, s, now()) for s in request.section_ids],
        )
    return {
        "sections": [
            {
                "section_id": s,
                "document": sections[s].document,
                "title": sections[s].title,
                "text": sections[s].text,
            }
            for s in request.section_ids
        ]
    }


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[dict[str, Any]]:
    """List the claims handlers."""
    with connect() as db:
        rows = db.execute("SELECT data FROM handlers ORDER BY handler_id").fetchall()
    return [json.loads(row["data"]) for row in rows]


class Step(BaseModel):
    """One step the agent took on a claim."""

    thread_id: str
    kind: Literal["tool_call", "tool_result", "message", "error", "usage", "detective"]
    text: str


class Decision(BaseModel):
    """A decision on a claim, with the payout and the reasons for it."""

    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    calculation: str
    reason: str
    policy_section: str


class Failure(BaseModel):
    """Why an attempt at a claim failed."""

    thread_id: str
    reason: str


class Payment(BaseModel):
    """A payment of an approved claim."""

    amount: float


class SignOff(BaseModel):
    """A handler's sign-off on a payout over the approval limit."""

    handler_id: str


def require_status(
    db: sqlite3.Connection, claim_id: str, status: str, refusal: str
) -> None:
    """Raise a 404 for an unknown claim, or a 409 if it is not in the given state."""
    row = db.execute(
        "SELECT status FROM claims WHERE claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"No claim {claim_id}")
    if row["status"] != status:
        raise HTTPException(409, f"Claim {claim_id} {refusal}.")


def set_status(db: sqlite3.Connection, claim_id: str, status: str) -> None:
    """Move a claim to a new state."""
    db.execute("UPDATE claims SET status = ? WHERE claim_id = ?", (status, claim_id))


def insert_once(
    db: sqlite3.Connection, sql: str, values: tuple[Any, ...], refusal: str
) -> None:
    """Insert a record that may exist only once, refusing a second with a 409."""
    try:
        db.execute(sql, values)
    except sqlite3.IntegrityError as error:
        raise HTTPException(409, refusal) from error


def add_step(
    db: sqlite3.Connection, claim_id: str, thread_id: str, kind: str, text: str
) -> int:
    """Add one step to a claim's record and return its id."""
    cursor = db.execute(
        "INSERT INTO steps (claim_id, thread_id, kind, text, recorded_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (claim_id, thread_id, kind, text, now()),
    )
    return cursor.lastrowid or 0


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> dict[str, Any]:
    """Mark a waiting claim as in progress."""
    with connect() as db:
        started = db.execute(
            "UPDATE claims SET status = 'in_progress'"
            " WHERE claim_id = ? AND status = 'waiting'",
            (claim_id,),
        ).rowcount
        if not started:
            require_status(
                db, claim_id, "waiting", "is not waiting, so it cannot start"
            )
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/run", operation_id="run_agent")
def run_agent(claim_id: str, background_tasks: BackgroundTasks) -> dict[str, str]:
    """Start the UnderCover Agent on a waiting claim and return the run's thread id."""
    with connect() as db:
        require_status(
            db, claim_id, "waiting", "is not waiting, so the agent cannot start"
        )
    thread_id = uuid.uuid4().hex
    background_tasks.add_task(claim_agent.run_claim, claim_id, thread_id)
    return {"thread_id": thread_id}


@app.post("/api/claims/{claim_id}/fail", operation_id="fail_claim")
def fail_claim(claim_id: str, failure: Failure) -> dict[str, Any]:
    """Record a failed attempt at a claim, which goes back to the queue or a handler."""
    with connect() as db:
        require_status(
            db, claim_id, "in_progress", "is not in progress, so it cannot fail"
        )
        db.execute(
            "INSERT INTO failures (claim_id, thread_id, reason, failed_at)"
            " VALUES (?, ?, ?, ?)",
            (claim_id, failure.thread_id, failure.reason, now()),
        )
        left = failure_count(db, claim_id) >= MAX_FAILURES
        outcome = (
            "It has failed twice, so it is left for a handler."
            if left
            else "The claim is back in the queue to be tried again."
        )
        add_step(
            db, claim_id, failure.thread_id, "error", f"{failure.reason} {outcome}"
        )
        set_status(db, claim_id, "needs_handler" if left else "waiting")
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="record_step")
def record_step(claim_id: str, step: Step) -> dict[str, int]:
    """Record one step the agent took on a claim."""
    with connect() as db:
        claim_detail(db, claim_id)
        step_id = add_step(db, claim_id, step.thread_id, step.kind, step.text)
    return {"step_id": step_id}


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[dict[str, Any]]:
    """List the steps the agent took on a claim, oldest first."""
    with connect() as db:
        claim_detail(db, claim_id)
        rows = db.execute(
            "SELECT step_id, thread_id, kind, text, recorded_at FROM steps"
            " WHERE claim_id = ? ORDER BY step_id",
            (claim_id,),
        ).fetchall()
    return [dict(row) for row in rows]


class Usage(BaseModel):
    """What one attempt at a claim took: its time, model calls, tokens and cost."""

    thread_id: str
    started_at: str
    finished_at: str
    seconds: float = Field(ge=0)
    model_calls: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0)


def euros(amount: float) -> str:
    """Format a small cost in euros, such as €0.0012."""
    return f"€{amount:,.4f}"


@app.post("/api/claims/{claim_id}/usage", operation_id="record_usage")
def record_usage(claim_id: str, usage: Usage) -> dict[str, Any]:
    """Record the time, tokens and cost of one attempt at a claim."""
    rate = exchange.usd_per_eur()
    cost_eur = None if rate is None else round(usage.cost_usd / rate, 8)
    with connect() as db:
        claim_detail(db, claim_id)
        db.execute(
            "INSERT INTO usage (claim_id, thread_id, started_at, finished_at, seconds,"
            " model_calls, input_tokens, output_tokens, cost_usd, cost_eur,"
            " usd_per_eur) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                usage.thread_id,
                usage.started_at,
                usage.finished_at,
                usage.seconds,
                usage.model_calls,
                usage.input_tokens,
                usage.output_tokens,
                usage.cost_usd,
                cost_eur,
                rate,
            ),
        )
        cost = euros(cost_eur) if cost_eur is not None else f"${usage.cost_usd:,.4f}"
        add_step(
            db,
            claim_id,
            usage.thread_id,
            "usage",
            f"{usage.model_calls} model calls, {usage.input_tokens:,} tokens in,"
            f" {usage.output_tokens:,} out, {usage.seconds:.1f} seconds, {cost}",
        )
    return usage.model_dump() | {"cost_eur": cost_eur, "usd_per_eur": rate}


@app.get("/api/results", operation_id="list_results")
def list_results() -> list[dict[str, Any]]:
    """List the agent's time, tokens and cost per claim, scored against the handlers."""
    with connect() as db:
        usage = {
            row["claim_id"]: row
            for row in db.execute(
                """SELECT claim_id, COUNT(*) AS attempts, SUM(seconds) AS seconds,
                          SUM(input_tokens) AS input_tokens,
                          SUM(output_tokens) AS output_tokens,
                          SUM(cost_eur) AS cost_eur, COUNT(cost_eur) AS costed
                   FROM usage GROUP BY claim_id"""
            )
        }
        decisions = {
            row["claim_id"]: row
            for row in db.execute(
                "SELECT claim_id, decision, payout_cents FROM decisions"
            )
        }
    key = scoring.answer_key() if decisions else {}
    results = []
    for claim_id in sorted(usage.keys() | decisions.keys()):
        row = usage.get(claim_id)
        result: dict[str, Any] = {
            "claim_id": claim_id,
            "attempts": row["attempts"] if row else 0,
            "seconds": row["seconds"] if row else None,
            "input_tokens": row["input_tokens"] if row else None,
            "output_tokens": row["output_tokens"] if row else None,
            "cost_eur": row["cost_eur"]
            if row and row["costed"] == row["attempts"]
            else None,
            "decision_correct": None,
            "payout_correct": None,
            "handler_decision": None,
            "handler_payout": None,
        }
        decided = decisions.get(claim_id)
        if decided and claim_id in key:
            result |= scoring.score(
                decided["decision"], decided["payout_cents"], key[claim_id]
            )
        results.append(result)
    return results


@app.get("/api/accuracy", operation_id="get_accuracy")
def get_accuracy() -> dict[str, Any]:
    """Score the claims the agent decided in its runs against the handlers."""
    with connect() as db:
        rows = db.execute(
            """SELECT d.claim_id, d.decision, d.payout_cents FROM decisions d
               WHERE EXISTS (SELECT 1 FROM usage u WHERE u.claim_id = d.claim_id)"""
        ).fetchall()
    key = scoring.answer_key() if rows else {}
    return scoring.accuracy(
        [
            (row["decision"], row["payout_cents"], key[row["claim_id"]])
            for row in rows
            if row["claim_id"] in key
        ]
    )


def check_payout(decision: Decision, payout_cents: int, claimed_cents: int) -> None:
    """Raise a 409 if the payout does not fit the decision."""
    if decision.decision != "approve":
        if payout_cents != 0:
            raise HTTPException(409, "A decline or a referral has a payout of $0.00.")
        return
    if payout_cents <= 0:
        raise HTTPException(409, "An approval needs a payout above $0.00.")
    if payout_cents > claimed_cents:
        raise HTTPException(
            409,
            f"The payout of {money(payout_cents)} is more than"
            f" the {money(claimed_cents)} claimed.",
        )


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: Decision) -> dict[str, Any]:
    """Record the decision on an in-progress claim."""
    with connect() as db:
        require_status(
            db, claim_id, "in_progress", "is not in progress, so it cannot be decided"
        )
        claim = find(db, "claims", "claim_id", claim_id)
        payout_cents = cents(decision.payout)
        check_payout(decision, payout_cents, cents(claim["amount_claimed"]))
        insert_once(
            db,
            "INSERT INTO decisions VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                claim_id,
                decision.decision,
                payout_cents,
                decision.calculation,
                decision.reason,
                decision.policy_section,
                now(),
            ),
            f"Claim {claim_id} already has a decision.",
        )
        held = decision.decision == "approve" and payout_cents > APPROVAL_LIMIT_CENTS
        set_status(db, claim_id, "awaiting_signoff" if held else "decided")
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/pay", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: Payment) -> dict[str, Any]:
    """Pay an approved claim the approved payout."""
    with connect() as db:
        claim = claim_detail(db, claim_id)
        decision = claim["decision"]
        if decision is None or decision["decision"] != "approve":
            raise HTTPException(409, f"Claim {claim_id} has no approval to pay.")
        if claim["payment"] is not None:
            raise HTTPException(409, f"Claim {claim_id} is already paid.")
        payout_cents = cents(decision["payout"])
        if cents(payment.amount) != payout_cents:
            raise HTTPException(
                409,
                f"The amount {money(cents(payment.amount))} does not match"
                f" the approved payout of {money(payout_cents)}.",
            )
        if payout_cents > APPROVAL_LIMIT_CENTS and claim["sign_off"] is None:
            raise HTTPException(
                409,
                f"A payout over {money(APPROVAL_LIMIT_CENTS)} needs a handler's"
                " sign-off before it can be paid. The payment is held.",
            )
        insert_once(
            db,
            "INSERT INTO payments VALUES (?, ?, ?)",
            (claim_id, payout_cents, now()),
            f"Claim {claim_id} is already paid.",
        )
        return claim_detail(db, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off")
def sign_off(claim_id: str, request: SignOff) -> dict[str, Any]:
    """Sign off a payout over the approval limit, which releases the payment."""
    with connect() as db:
        handler = find(db, "handlers", "handler_id", request.handler_id)
        require_status(db, claim_id, "awaiting_signoff", "is not waiting for sign-off")
        if not handler["can_approve_over_limit"]:
            raise HTTPException(
                403, f"{handler['name']} cannot approve payouts over the limit."
            )
        decided = now()
        payout_cents = cents(claim_detail(db, claim_id)["decision"]["payout"])
        insert_once(
            db,
            "INSERT INTO sign_offs VALUES (?, ?, ?)",
            (claim_id, request.handler_id, decided),
            f"Claim {claim_id} is already signed off.",
        )
        insert_once(
            db,
            "INSERT INTO payments VALUES (?, ?, ?)",
            (claim_id, payout_cents, decided),
            f"Claim {claim_id} is already paid.",
        )
        set_status(db, claim_id, "decided")
        return claim_detail(db, claim_id)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> dict[str, str]:
    """Get the agent's instructions for running the queue and for working a claim."""
    return {
        name: (INSTRUCTIONS / f"{name}.md").read_text(encoding="utf-8")
        for name in ("queue", "detective", "claim")
    }


class RunRequest(BaseModel):
    """A run of the queue agent, capped at a number of claims."""

    cap: int = Field(ge=1)


class Todo(BaseModel):
    """One item on the queue agent's to-do list."""

    task: str
    status: Literal["to_do", "in_progress", "done", "for_handler"]
    claim_id: str | None


class TodoList(BaseModel):
    """The queue agent's to-do list for a run."""

    todos: list[Todo]


class RunEnd(BaseModel):
    """How a run ended, with the summary for the handlers."""

    status: Literal["finished", "failed"]
    summary: str


def run_detail(db: sqlite3.Connection, run_id: str) -> dict[str, Any]:
    """Return a run with its to-do list, or raise a 404."""
    row = db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"No run {run_id}")
    return dict(row) | {"todos": json.loads(row["todos"])}


def require_no_run(db: sqlite3.Connection) -> None:
    """Raise a 409 if a run of the queue agent is going."""
    if db.execute("SELECT 1 FROM runs WHERE status = 'running'").fetchone():
        raise HTTPException(409, "A run is already going.")


@app.post("/api/reset", operation_id="reset_data")
def reset_data() -> dict[str, int]:
    """Reset the database to the seed data, clearing every decision, run and step."""
    with connect() as db:
        require_no_run(db)
        if db.execute("SELECT 1 FROM claims WHERE status = 'in_progress'").fetchone():
            raise HTTPException(
                409, "The agent is working on a claim. Reset once it has finished."
            )
        reset(db)
        return {"claims": db.execute("SELECT COUNT(*) FROM claims").fetchone()[0]}


@app.post("/api/runs", operation_id="start_run")
def start_run(request: RunRequest) -> dict[str, Any]:
    """Record the start of a run of the queue agent."""
    run_id = uuid.uuid4().hex
    with connect() as db:
        require_no_run(db)
        db.execute(
            "INSERT INTO runs VALUES (?, ?, 'running', '[]', '', ?, NULL)",
            (run_id, request.cap, now()),
        )
        return run_detail(db, run_id)


@app.post("/api/runs/queue", operation_id="run_queue")
def run_queue(request: RunRequest, background_tasks: BackgroundTasks) -> dict[str, Any]:
    """Start the queue agent on up to `cap` waiting claims and return its run."""
    run = start_run(request)
    background_tasks.add_task(queue_agent.work_queue, run["run_id"], request.cap)
    return run


@app.get("/api/runs/latest", operation_id="get_latest_run")
def get_latest_run() -> dict[str, Any] | None:
    """Get the latest run of the queue agent with its to-do list, if there is one."""
    with connect() as db:
        row = db.execute(
            "SELECT run_id FROM runs ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        return None if row is None else run_detail(db, row["run_id"])


@app.put("/api/runs/{run_id}/todos", operation_id="update_todos")
def update_todos(run_id: str, todo_list: TodoList) -> dict[str, Any]:
    """Replace a run's to-do list."""
    with connect() as db:
        run_detail(db, run_id)
        db.execute(
            "UPDATE runs SET todos = ? WHERE run_id = ?",
            (json.dumps([todo.model_dump() for todo in todo_list.todos]), run_id),
        )
        return run_detail(db, run_id)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: str, end: RunEnd) -> dict[str, Any]:
    """Record the end of a run with its summary for the handlers."""
    with connect() as db:
        run_detail(db, run_id)
        db.execute(
            "UPDATE runs SET status = ?, summary = ?, finished_at = ? WHERE run_id = ?",
            (end.status, end.summary, now(), run_id),
        )
        return run_detail(db, run_id)
