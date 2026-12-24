"""Transactional claim workflow and simulated payment controls."""

import json
import sqlite3
from collections.abc import Callable

from backend.models import ActivityInput, Decision, Payment, Retry, SignOff, Start
from backend.store import Store, cents, dollars, now


class ConflictError(Exception):
    """The requested transition is incompatible with persisted state."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ConflictError(message)


class Workflow:
    def __init__(self, store: Store):
        self.store = store

    def mutate(
        self, claim_id: str, action: Callable[[sqlite3.Connection, sqlite3.Row], None]
    ) -> None:
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
            if row is None:
                raise LookupError(f"Unknown claim: {claim_id}")
            action(db, row)

    def start(self, claim_id: str, request: Start) -> None:
        def action(db: sqlite3.Connection, row: sqlite3.Row) -> None:
            require(row["state"] == "waiting", "Claim is not waiting")
            db.execute(
                """UPDATE claims SET state='in_progress', thread_id=?, run_failed=0
                   WHERE id=?""",
                (request.thread_id, claim_id),
            )
            self.store.event(
                db, claim_id, request.thread_id, "run_started", "Agent run started"
            )

        self.mutate(claim_id, action)

    def retry(self, claim_id: str, request: Retry) -> None:
        def action(db: sqlite3.Connection, row: sqlite3.Row) -> None:
            require(
                row["state"] == "in_progress" and bool(row["run_failed"]),
                "Only a failed in-progress claim can be retried",
            )
            require(
                row["thread_id"] == request.failed_thread_id,
                "Failed thread is no longer current",
            )
            require(
                all(row[key] is None for key in ("decision", "sign_off", "payment")),
                "A recorded outcome cannot be replaced by retrying",
            )
            failure = db.execute(
                """SELECT id FROM activity WHERE claim_id=? AND thread_id=?
                   AND kind='run_failure' ORDER BY id DESC LIMIT 1""",
                (claim_id, request.failed_thread_id),
            ).fetchone()
            require(failure is not None, "Current attempt has no recorded failure")
            used = db.execute(
                "SELECT 1 FROM activity WHERE claim_id=? AND thread_id=?",
                (claim_id, request.thread_id),
            ).fetchone()
            require(
                request.thread_id != request.failed_thread_id and used is None,
                "Retry requires a fresh thread ID",
            )
            db.execute(
                "UPDATE claims SET thread_id=?, run_failed=0 WHERE id=?",
                (request.thread_id, claim_id),
            )
            self.store.event(
                db,
                claim_id,
                request.thread_id,
                "retry_requested",
                f"Retry of thread {request.failed_thread_id}; "
                f"failure event {failure['id']}",
            )
            self.store.event(
                db, claim_id, request.thread_id, "run_started", "Agent retry started"
            )

        self.mutate(claim_id, action)

    def decide(self, claim_id: str, request: Decision) -> None:
        def action(db: sqlite3.Connection, row: sqlite3.Row) -> None:
            require(
                row["state"] == "in_progress"
                and row["decision"] is None
                and not row["run_failed"],
                "Claim is not awaiting a decision",
            )
            require(
                row["thread_id"] == request.thread_id, "Thread does not own this run"
            )
            payout = cents(request.payout)
            require(
                request.outcome == "approve" or payout == 0,
                "Decline and refer decisions must have zero payout",
            )
            settings = self.store.record(db, "settings", "current")
            over_limit = payout > int(str(settings["payout_approval_limit_cents"]))
            state = "waiting_for_sign_off" if over_limit else "decided"
            db.execute(
                """UPDATE claims SET state=?, decision=?, payout_cents=?
                          WHERE id=?""",
                (state, request.model_dump_json(), payout, claim_id),
            )
            self.store.event(
                db,
                claim_id,
                request.thread_id,
                "decision",
                f"Decision recorded: {request.outcome}; USD {dollars(payout)}",
            )

        self.mutate(claim_id, action)

    def sign_off(self, claim_id: str, request: SignOff) -> None:
        def action(db: sqlite3.Connection, row: sqlite3.Row) -> None:
            require(
                row["state"] == "waiting_for_sign_off" and row["sign_off"] is None,
                "Claim is not waiting for sign-off",
            )
            handler = self.store.record(db, "handlers", request.handler_id)
            require(
                handler["can_approve_over_limit"] is True,
                "Handler cannot approve over the limit",
            )
            decision_id = db.execute(
                "SELECT id FROM activity WHERE claim_id=? AND kind='decision'",
                (claim_id,),
            ).fetchone()["id"]
            record = {
                "handler_id": request.handler_id,
                "timestamp": now(),
                "decision_id": decision_id,
                "amount": dollars(row["payout_cents"]),
            }
            db.execute(
                "UPDATE claims SET state='decided', sign_off=? WHERE id=?",
                (json.dumps(record), claim_id),
            )
            self.store.event(
                db,
                claim_id,
                row["thread_id"],
                "sign_off",
                f"Signed off by {handler['name']} for USD {record['amount']}",
            )

        self.mutate(claim_id, action)

    def pay(self, claim_id: str, request: Payment) -> None:
        def action(db: sqlite3.Connection, row: sqlite3.Row) -> None:
            require(row["decision"] is not None, "No approved decision")
            decision = Decision.model_validate_json(row["decision"])
            require(
                request.decision_thread_id == decision.thread_id,
                "Payment does not belong to the approved decision's thread",
            )
            require(decision.outcome == "approve", "Only approved claims can be paid")
            require(row["state"] == "decided", "Human sign-off is required")
            require(row["payment"] is None, "Claim has already been paid")
            require(
                cents(request.amount) == row["payout_cents"],
                "Payment must equal the approved payout",
            )
            settings = self.store.record(db, "settings", "current")
            limit = int(str(settings["payout_approval_limit_cents"]))
            require(
                row["payout_cents"] <= limit or row["sign_off"] is not None,
                "Human sign-off is required",
            )
            record = {"timestamp": now(), "amount": dollars(row["payout_cents"])}
            db.execute(
                "UPDATE claims SET payment=? WHERE id=?", (json.dumps(record), claim_id)
            )
            self.store.event(
                db,
                claim_id,
                row["thread_id"],
                "payment",
                f"Simulated payment: USD {record['amount']}",
            )

        self.mutate(claim_id, action)

    def add_activity(self, claim_id: str, request: ActivityInput) -> None:
        def action(db: sqlite3.Connection, row: sqlite3.Row) -> None:
            require(
                row["thread_id"] == request.thread_id, "Thread does not own this run"
            )
            require(not row["run_failed"], "Attempt has already failed")
            if request.kind == "run_failure":
                db.execute("UPDATE claims SET run_failed=1 WHERE id=?", (claim_id,))
            self.store.event(
                db, claim_id, request.thread_id, request.kind, request.summary
            )

        self.mutate(claim_id, action)
