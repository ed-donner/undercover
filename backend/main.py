"""The UnderCover backend."""

import json
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException

from backend import db, documents, runs
from backend.models import (
    Claim,
    ClaimHistory,
    ClaimSummary,
    Decision,
    Handler,
    Instructions,
    NewDecision,
    NewPayment,
    NewRead,
    NewRelease,
    NewSignOff,
    NewStep,
    Payment,
    Policy,
    Read,
    Section,
    SignOff,
    Step,
)
from backend.seed import read, seed

COMPANY = read("company.json")
LIMIT: float = COMPANY["payout_approval_limit"]
MAX_FAILURES = 2
INSTRUCTIONS = Path(__file__).parent / "instructions"

QUEUE = """
SELECT claim_id, customer_id, status, failures, decision, payout,
    json_extract(customers.record, '$.name') AS customer_name,
    json_extract(claims.record, '$.claim_type') AS claim_type,
    json_extract(claims.record, '$.summary') AS summary,
    json_extract(claims.record, '$.submitted_on') AS submitted_on,
    json_extract(claims.record, '$.amount_claimed') AS amount_claimed
FROM claims JOIN customers USING (customer_id)
ORDER BY position
"""
CLAIM = "SELECT * FROM claims WHERE claim_id = ?"
POLICY = "SELECT record FROM policies WHERE policy_id = ?"
CUSTOMER = "SELECT record FROM customers WHERE customer_id = ?"
HANDLER = "SELECT record FROM handlers WHERE handler_id = ?"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database the first time the backend starts."""
    if not db.path().exists():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
app.include_router(documents.router)
app.include_router(runs.router)


def one(connection: sqlite3.Connection, query: str, key: str) -> sqlite3.Row:
    """Return the row the query finds for the key, or answer 404."""
    row = connection.execute(query, (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"{key} not found")
    return row


def record(connection: sqlite3.Connection, query: str, key: str) -> dict[str, object]:
    """Return the JSON record the query finds for the key, or answer 404."""
    return json.loads(one(connection, query, key)["record"])


def to_claim(connection: sqlite3.Connection, row: sqlite3.Row) -> Claim:
    """Build the full claim from its row."""
    decision = sign_off = payment = None
    if row["decision"]:
        decision = Decision.model_validate(dict(row))
    if row["signed_off_by"]:
        handler = record(connection, HANDLER, row["signed_off_by"])
        sign_off = SignOff(
            handler_id=row["signed_off_by"],
            handler_name=str(handler["name"]),
            signed_off_at=row["signed_off_at"],
        )
    if row["paid_at"]:
        payment = Payment(amount=row["paid_amount"], paid_at=row["paid_at"])
    reads = connection.execute(
        "SELECT read_id, document, section, title, read_at FROM reads"
        " WHERE claim_id = ? ORDER BY read_id",
        (row["claim_id"],),
    ).fetchall()
    return Claim.model_validate(
        json.loads(row["record"])
        | {
            "status": row["status"],
            "failures": row["failures"],
            "decision": decision,
            "sign_off": sign_off,
            "payment": payment,
            "reads": [Read.model_validate(dict(read)) for read in reads],
        }
    )


def money(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def require(row: sqlite3.Row, status: str) -> None:
    """Answer 409 unless the claim is in the status the operation needs."""
    if row["status"] != status:
        raise HTTPException(
            409,
            f"{row['claim_id']} is {row['status'].replace('_', ' ')}, "
            f"not {status.replace('_', ' ')}",
        )


def insert_step(
    connection: sqlite3.Connection, claim_id: str, kind: str, text: str
) -> sqlite3.Row:
    """Record one step on a claim and return it."""
    return connection.execute(
        "INSERT INTO steps (claim_id, kind, text, created_at) VALUES (?, ?, ?, ?)"
        " RETURNING step_id, kind, text, created_at",
        (claim_id, kind, text, db.now()),
    ).fetchone()


def pay(connection: sqlite3.Connection, row: sqlite3.Row, amount: float) -> None:
    """Record the payment of an approved claim, unless a rule blocks it."""
    claim_id = row["claim_id"]
    if row["decision"] != "approve":
        raise HTTPException(409, f"{claim_id} has no approval to pay")
    if row["paid_at"]:
        raise HTTPException(409, f"{claim_id} is already paid")
    if amount != row["payout"]:
        raise HTTPException(
            409, f"The approved payout for {claim_id} is {money(row['payout'])}"
        )
    if amount > LIMIT and not row["signed_off_by"]:
        raise HTTPException(
            403, f"A payout over {money(LIMIT)} needs a handler's sign-off."
        )
    connection.execute(
        "UPDATE claims SET paid_amount = ?, paid_at = ? WHERE claim_id = ?",
        (amount, db.now(), claim_id),
    )


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List the claims queue in order, with each claim's status and decision."""
    with db.connect() as connection:
        rows = connection.execute(QUEUE).fetchall()
    return [ClaimSummary.model_validate(dict(row)) for row in rows]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> Claim:
    """Get one claim in full, with its decision, sign-off and payment."""
    with db.connect() as connection:
        return to_claim(connection, one(connection, CLAIM, claim_id))


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str) -> Policy:
    """Get one policy, with its plan, add-ons, trip and travelers."""
    with db.connect() as connection:
        return Policy.model_validate(record(connection, POLICY, policy_id))


@app.get("/api/customers/{customer_id}/history", operation_id="get_claim_history")
def get_claim_history(customer_id: str) -> ClaimHistory:
    """Get a customer's name and earlier claims, without their contact details."""
    with db.connect() as connection:
        return ClaimHistory.model_validate(record(connection, CUSTOMER, customer_id))


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with db.connect() as connection:
        rows = connection.execute("SELECT record FROM handlers").fetchall()
    return [Handler.model_validate_json(row["record"]) for row in rows]


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for running the queue and for working a claim."""
    return Instructions(
        queue=(INSTRUCTIONS / "queue.md").read_text(encoding="utf-8"),
        claim=(INSTRUCTIONS / "claim.md").read_text(encoding="utf-8"),
    )


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> Claim:
    """Move a waiting claim to in progress as the agent starts work on it."""
    with db.connect() as connection:
        require(one(connection, CLAIM, claim_id), "waiting")
        connection.execute(
            "UPDATE claims SET status = 'in_progress' WHERE claim_id = ?", (claim_id,)
        )
    return get_claim(claim_id)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[Step]:
    """List the agent's steps on a claim, in order."""
    with db.connect() as connection:
        one(connection, CLAIM, claim_id)
        rows = connection.execute(
            "SELECT step_id, kind, text, created_at FROM steps"
            " WHERE claim_id = ? ORDER BY step_id",
            (claim_id,),
        ).fetchall()
    return [Step.model_validate(dict(row)) for row in rows]


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step")
def add_step(claim_id: str, step: NewStep) -> Step:
    """Record one step of the agent's work on a claim."""
    with db.connect() as connection:
        one(connection, CLAIM, claim_id)
        row = insert_step(connection, claim_id, step.kind, step.text)
    return Step.model_validate(dict(row))


@app.post("/api/claims/{claim_id}/reads", operation_id="read_section")
def read_section(claim_id: str, wanted: NewRead) -> Section:
    """Read a section of the wording or the manual for a claim, and record the read."""
    with db.connect() as connection:
        one(connection, CLAIM, claim_id)
        section = documents.section(wanted.document, wanted.section)
        connection.execute(
            "INSERT INTO reads (claim_id, document, section, title, read_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (claim_id, section.document, section.section, section.title, db.now()),
        )
    return section


@app.post("/api/claims/{claim_id}/release", operation_id="release_claim")
def release_claim(claim_id: str, release: NewRelease) -> Claim:
    """Send a failed claim back to the queue, or to a handler after two failures."""
    with db.connect() as connection:
        row = one(connection, CLAIM, claim_id)
        require(row, "in_progress")
        failures = row["failures"] + 1
        left = failures >= MAX_FAILURES
        connection.execute(
            "UPDATE claims SET status = ?, failures = ? WHERE claim_id = ?",
            ("left_for_handler" if left else "waiting", failures, claim_id),
        )
        outcome = "Left for a handler." if left else "Back in the queue."
        insert_step(
            connection,
            claim_id,
            "error",
            f"Attempt {failures} failed: {release.reason.rstrip('.')}. {outcome}",
        )
    return get_claim(claim_id)


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, decision: NewDecision) -> Claim:
    """Record the decision on a claim in progress and return the claim's status."""
    over_limit = decision.decision == "approve" and decision.payout > LIMIT
    with db.connect() as connection:
        require(one(connection, CLAIM, claim_id), "in_progress")
        connection.execute(
            "UPDATE claims SET status = ?, decision = ?, payout = ?, reason = ?,"
            " policy_section = ?, decided_at = ? WHERE claim_id = ?",
            (
                "waiting_for_sign_off" if over_limit else "decided",
                decision.decision,
                decision.payout,
                decision.reason,
                decision.policy_section,
                db.now(),
                claim_id,
            ),
        )
    return get_claim(claim_id)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: NewPayment) -> Claim:
    """Pay an approved claim its payout, which over the limit needs a sign-off."""
    with db.connect() as connection:
        pay(connection, one(connection, CLAIM, claim_id), payment.amount)
    return get_claim(claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: NewSignOff) -> Claim:
    """Sign off an approval over the limit for a handler, which pays it."""
    with db.connect() as connection:
        row = one(connection, CLAIM, claim_id)
        handler = record(connection, HANDLER, sign_off.handler_id)
        require(row, "waiting_for_sign_off")
        if not handler["can_approve_over_limit"]:
            raise HTTPException(
                403, f"{handler['name']} can't sign off payouts over {money(LIMIT)}"
            )
        connection.execute(
            "UPDATE claims SET status = 'decided', signed_off_by = ?,"
            " signed_off_at = ? WHERE claim_id = ?",
            (sign_off.handler_id, db.now(), claim_id),
        )
        pay(connection, one(connection, CLAIM, claim_id), row["payout"])
    return get_claim(claim_id)
