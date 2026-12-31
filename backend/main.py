"""The UnderCover claims API."""

import difflib
import json
import logging
import os
import re
import secrets
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from mangum import Mangum
from pydantic import BaseModel, Field, field_validator

from backend import judge
from backend.agent_client import (
    AgentCallError,
    AgentOutcomeUnknown,
    AgentRefused,
    AgentRejected,
    AgentUnavailable,
    invoke_agent,
)
from backend.auth import verify_supabase_token
from backend.context_data import load_documents, load_plan_rules
from backend.database import DatabaseTransaction, create_database
from backend.payout import Benefit, Line, configure_plans, work_out_payout
from backend.prompts import CLAIM_PROMPT

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIST = ROOT / "dashboard" / "dist"
IS_LAMBDA = bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
DB = create_database(initialize_schema=not IS_LAMBDA)
DB_LOCK = threading.RLock()
CLAIM_LOCK = threading.RLock()
CLAIMS: dict[str, dict] = {}
POLICIES: dict[str, dict] = {}
CUSTOMERS: dict[str, dict] = {}
PLANS: dict[str, dict] = {}
PLAN_RULES: dict = {}
COMPANY: dict = {}
RUNS: dict[str, dict] = {}
MIN_REASON_SENTENCES = 2
MAX_REASON_SENTENCES = 3
logger = logging.getLogger(__name__)
WORK_EXPIRY_SECONDS = 300
AGENT_STOPPED_REASON = "The agent stopped answering"


def seed_improvement_state(reset: bool) -> None:
    """Create and seed versioned configuration, recipe and setting records."""
    for statement in (
        "CREATE TABLE IF NOT EXISTS configuration_versions ("
        "version INTEGER PRIMARY KEY, payload TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS configuration_state ("
        "id INTEGER PRIMARY KEY, current_version INTEGER NOT NULL)",
        "CREATE TABLE IF NOT EXISTS recipe_versions ("
        "version INTEGER PRIMARY KEY, payload TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS recipe_state ("
        "id INTEGER PRIMARY KEY, current_version INTEGER NOT NULL)",
        "CREATE TABLE IF NOT EXISTS improvement_settings ("
        "id INTEGER PRIMARY KEY, payload TEXT NOT NULL, "
        "changed_by TEXT NOT NULL, changed_at TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS setting_history ("
        "id TEXT PRIMARY KEY, payload TEXT NOT NULL, "
        "changed_by TEXT NOT NULL, changed_at TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS evaluation_grades ("
        "evaluation_id TEXT NOT NULL, claim_id TEXT NOT NULL, "
        "payload TEXT NOT NULL, PRIMARY KEY (evaluation_id, claim_id))",
        "CREATE TABLE IF NOT EXISTS improvement_rounds ("
        "id TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    ):
        DB.execute(statement)
    if reset:
        for table in (
            "DELETE FROM evaluation_grades",
            "DELETE FROM configuration_versions",
            "DELETE FROM configuration_state",
            "DELETE FROM recipe_versions",
            "DELETE FROM recipe_state",
            "DELETE FROM improvement_settings",
            "DELETE FROM setting_history",
            "DELETE FROM improvement_rounds",
        ):
            DB.execute(table)
    if (
        DB.execute("SELECT version FROM configuration_versions LIMIT 1").fetchone()
        is None
    ):
        configuration = {
            "version": 1,
            "instructions": CLAIM_PROMPT,
            "model": "openai/gpt-6-luna",
            "reasoning_effort": "low",
            "reason": "Initial claim agent configuration.",
            "proposed_by": "UnderCover",
            "approved_by": "UnderCover",
            "approved_at": datetime.now(UTC).isoformat(),
        }
        DB.execute(
            "INSERT INTO configuration_versions VALUES (?, ?)",
            (1, json.dumps(configuration)),
        )
        DB.execute("INSERT INTO configuration_state VALUES (1, 1)")
    if DB.execute("SELECT version FROM recipe_versions LIMIT 1").fetchone() is None:
        recipe = {
            "version": 1,
            "recipe": (ROOT / "data" / "improver_recipe.md").read_text(
                encoding="utf-8"
            ),
            "reason": "Initial improvement recipe from the Week 2 Day 5 lab.",
            "proposed_by": "UnderCover",
            "approved_by": "UnderCover",
            "approved_at": datetime.now(UTC).isoformat(),
        }
        DB.execute("INSERT INTO recipe_versions VALUES (?, ?)", (1, json.dumps(recipe)))
        DB.execute("INSERT INTO recipe_state VALUES (1, 1)")
    if (
        DB.execute("SELECT id FROM improvement_settings WHERE id = 1").fetchone()
        is None
    ):
        defaults = json.loads(
            (ROOT / "data" / "improvement_settings.json").read_text(encoding="utf-8")
        )
        settings = {"approval_limit": COMPANY["payout_approval_limit"], **defaults}
        changed_at = datetime.now(UTC).isoformat()
        DB.execute(
            "INSERT INTO improvement_settings VALUES (1, ?, ?, ?)",
            (json.dumps(settings), "System", changed_at),
        )
        DB.execute(
            "INSERT INTO setting_history VALUES (?, ?, ?, ?)",
            (str(uuid.uuid4()), json.dumps(settings), "System", changed_at),
        )


def seed_security_records() -> None:
    """Add the isolated security claim and its reference records to operations."""
    security_root = ROOT / "data" / "security"
    for name, target, key in (
        ("claims", CLAIMS, "claim_id"),
        ("policies", POLICIES, "policy_id"),
        ("customers", CUSTOMERS, "customer_id"),
    ):
        rows = json.loads((security_root / f"{name}.json").read_text(encoding="utf-8"))
        target.update({row[key]: row for row in rows})


def load_reference_data() -> None:
    """Load packaged reference records without writing to the database."""
    for name, target in (
        ("claims", CLAIMS),
        ("policies", POLICIES),
        ("customers", CUSTOMERS),
    ):
        target.clear()
        rows = json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8"))
        if isinstance(rows, dict):
            rows = rows["plans"]
        key = {
            "claims": "claim_id",
            "policies": "policy_id",
            "customers": "customer_id",
        }[name]
        target.update({row[key]: row for row in rows})
    seed_security_records()
    COMPANY.clear()
    COMPANY.update(
        json.loads((ROOT / "data" / "company.json").read_text(encoding="utf-8"))
    )


def ensure_plan_rules() -> dict:
    """Load the seeded plan rules from the app database when needed."""
    if not PLAN_RULES:
        row = DB.execute("SELECT payload FROM plan_rules WHERE id = 1").fetchone()
        if row is None:
            raise RuntimeError("Plan rules have not been seeded")
        PLAN_RULES.update(json.loads(row["payload"]))
        PLANS.clear()
        PLANS.update({plan["plan"]: plan for plan in PLAN_RULES["plans"]})
        configure_plans(PLAN_RULES)
    return PLAN_RULES


def activity_record(
    kind: str,
    name: str,
    message: str,
    details: dict[str, Any] | None = None,
    sources: list[dict[str, str]] | None = None,
) -> dict:
    """Create the stable activity shape shared by the agent and dashboard."""
    return {
        "kind": kind,
        "name": name,
        "message": message,
        "details": details or {},
        "sources": sources or [],
    }


def add_activity(claim: dict, entry: dict) -> None:
    """Append one structured claim activity entry."""
    claim.setdefault("activity", []).append(entry)


def seed(reset: bool = True) -> None:
    """Load operational data and optionally reset the claim queue and runs."""
    load_reference_data()
    DB.execute(
        "CREATE TABLE IF NOT EXISTS claims (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS documents (name TEXT PRIMARY KEY, "
        "version TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL)"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS plan_rules (id INTEGER PRIMARY KEY, "
        "payload TEXT NOT NULL)"
    )
    plan_rules = load_plan_rules()
    DB.execute(
        "INSERT INTO plan_rules VALUES (1, ?) ON CONFLICT(id) DO UPDATE "
        "SET payload = excluded.payload",
        (json.dumps(plan_rules),),
    )
    PLAN_RULES.clear()
    PLAN_RULES.update(plan_rules)
    PLANS.clear()
    PLANS.update({plan["plan"]: plan for plan in plan_rules["plans"]})
    configure_plans(plan_rules)
    for name, document in load_documents().items():
        DB.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?) ON CONFLICT(name) DO UPDATE "
            "SET version = excluded.version, content = excluded.content, "
            "source = excluded.source",
            (
                name,
                document["version"],
                document["content"],
                json.dumps(document["source"]),
            ),
        )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, payload TEXT NOT NULL, "
        "created_at TEXT NOT NULL)"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS work_coordination ("
        "id INTEGER PRIMARY KEY, active_id TEXT, active_kind TEXT, "
        "started_at TEXT, heartbeat_at TEXT)"
    )
    DB.execute(
        "INSERT INTO work_coordination VALUES (1, NULL, NULL, NULL, NULL) "
        "ON CONFLICT(id) DO NOTHING"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS model_usage ("
        "id TEXT PRIMARY KEY, claim_id TEXT NOT NULL, "
        "run_id TEXT, model TEXT NOT NULL, input_tokens INTEGER NOT NULL, "
        "output_tokens INTEGER NOT NULL, cost REAL NOT NULL, seconds REAL NOT NULL)"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS evaluation_answers ("
        "evaluation_id TEXT NOT NULL, claim_id TEXT NOT NULL, answer TEXT NOT NULL, "
        "PRIMARY KEY (evaluation_id, claim_id))"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS held_out_claims (id TEXT PRIMARY KEY, "
        "payload TEXT NOT NULL)"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS answer_key (dataset TEXT NOT NULL, "
        "id TEXT NOT NULL, "
        "payload TEXT NOT NULL, PRIMARY KEY (dataset, id))"
    )
    DB.execute(
        "CREATE TABLE IF NOT EXISTS handlers (email TEXT PRIMARY KEY, "
        "payload TEXT NOT NULL)"
    )
    seed_improvement_state(reset)
    handlers = json.loads(
        (ROOT / "data" / "handlers.json").read_text(encoding="utf-8-sig")
    )
    for handler in handlers:
        DB.execute(
            "INSERT INTO handlers VALUES (?, ?) ON CONFLICT(email) DO UPDATE "
            "SET payload = excluded.payload",
            (handler["email"], json.dumps(handler)),
        )
    if reset:
        RUNS.clear()
        DB.execute(
            "UPDATE work_coordination SET active_id = NULL, active_kind = NULL, "
            "started_at = NULL, heartbeat_at = NULL WHERE id = 1"
        )
        DB.execute("DELETE FROM claims")
        DB.execute("DELETE FROM runs")
        DB.execute("DELETE FROM model_usage")
        DB.execute("DELETE FROM evaluation_answers")
        DB.execute("DELETE FROM held_out_claims")
        DB.execute("DELETE FROM answer_key")
    for claim in CLAIMS.values():
        existing = DB.execute(
            "SELECT payload FROM claims WHERE id = ?", (claim["claim_id"],)
        ).fetchone()
        if existing is not None:
            continue
        seeded_claim = {
            **claim,
            "status": "waiting",
            "decision": None,
            "activity": [
                activity_record(
                    "status", "UnderCover", "Claim received and ready for review."
                )
            ],
            "signed_off": False,
            "paid_amount": None,
            "attempts": 0,
        }
        DB.execute(
            "INSERT INTO claims VALUES (?, ?)",
            (claim["claim_id"], json.dumps(seeded_claim)),
        )
    eval_root = ROOT / "data" / "evals"
    for claim in json.loads(
        (eval_root / "held_out_claims.json").read_text(encoding="utf-8")
    ):
        DB.execute(
            "INSERT INTO held_out_claims VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
            (claim["claim_id"], json.dumps(claim)),
        )
    for dataset, filename in (
        ("queue", "decisions.json"),
        ("held_out", "held_out_decisions.json"),
    ):
        for decision in json.loads((eval_root / filename).read_text(encoding="utf-8")):
            DB.execute(
                "INSERT INTO answer_key VALUES (?, ?, ?) "
                "ON CONFLICT(dataset, id) DO NOTHING",
                (dataset, decision["claim_id"], json.dumps(decision)),
            )
    DB.commit()


def save_run(run: dict) -> None:
    """Persist a changed run record."""
    with DB_LOCK:
        DB.execute(
            "INSERT INTO runs (id, payload, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET payload = excluded.payload",
            (run["run_id"], json.dumps(run), run["created_at"]),
        )
        DB.commit()
        RUNS[run["run_id"]] = run


def get_run(run_id: str) -> dict | None:
    """Load a run from persistent storage, even after a backend restart."""
    row = DB.execute("SELECT payload FROM runs WHERE id = ?", (run_id,)).fetchone()
    return json.loads(row["payload"]) if row else None


def _write_run(transaction: DatabaseTransaction, run: dict) -> None:
    transaction.execute(
        "UPDATE runs SET payload = ? WHERE id = ?",
        (json.dumps(run), run["run_id"]),
    )


def _write_round(transaction: DatabaseTransaction, record: dict) -> None:
    transaction.execute(
        "UPDATE improvement_rounds SET payload = ? WHERE id = ?",
        (json.dumps(record), record["round_id"]),
    )


def _stop_owned_work(
    transaction: DatabaseTransaction,
    work_id: str,
    kind: str,
    reason: str,
    stopped_at: str,
) -> None:
    """Stop only the run or round whose coordination lease expired."""
    if kind == "run":
        row = transaction.execute(
            "SELECT payload FROM runs WHERE id = ?", (work_id,)
        ).fetchone()
        if row:
            run = json.loads(row["payload"])
            if run.get("status") == "in_progress":
                run.update(
                    status="stopped", stop_reason=reason, completed_at=stopped_at
                )
                _write_run(transaction, run)
                RUNS[work_id] = run
        return

    row = transaction.execute(
        "SELECT payload FROM improvement_rounds WHERE id = ?", (work_id,)
    ).fetchone()
    if not row:
        return
    record = json.loads(row["payload"])
    if record.get("status") not in ("complete", "stopped", "failed"):
        record.update(
            status="stopped",
            stop_requested=True,
            stop_reason=reason,
            updated_at=stopped_at,
        )
        _write_round(transaction, record)
    for evaluation in record.get("evaluation_runs", []):
        run_row = transaction.execute(
            "SELECT payload FROM runs WHERE id = ?", (evaluation["run_id"],)
        ).fetchone()
        if not run_row:
            continue
        run = json.loads(run_row["payload"])
        if run.get("status") == "in_progress":
            run.update(status="stopped", stop_reason=reason, completed_at=stopped_at)
            _write_run(transaction, run)
            RUNS[run["run_id"]] = run


def _active_work_detail(transaction: DatabaseTransaction, row: dict) -> str:
    if row.get("active_kind") == "round":
        return "An improvement round is already working"
    run_row = transaction.execute(
        "SELECT payload FROM runs WHERE id = ?", (row.get("active_id"),)
    ).fetchone()
    run = json.loads(run_row["payload"]) if run_row else {}
    if run.get("run_type") == "evaluation":
        return "An evaluation is already running"
    return "A dispatch is already running"


def _release_expired_work(
    transaction: DatabaseTransaction, now: datetime
) -> dict | None:
    row = transaction.execute(
        "SELECT active_id, active_kind, started_at, heartbeat_at "
        "FROM work_coordination WHERE id = 1"
    ).fetchone()
    if not row or not row.get("active_id"):
        return None
    last_seen = row.get("heartbeat_at") or row.get("started_at")
    cutoff = (now - timedelta(seconds=WORK_EXPIRY_SECONDS)).isoformat()
    if last_seen and last_seen > cutoff:
        return row
    stopped_at = now.isoformat()
    released = transaction.execute(
        "UPDATE work_coordination SET active_id = NULL, active_kind = NULL, "
        "started_at = NULL, heartbeat_at = NULL WHERE id = 1 AND active_id = ? "
        "AND active_kind = ? AND COALESCE(heartbeat_at, started_at) <= ?",
        (row["active_id"], row["active_kind"], cutoff),
    )
    if released.rowcount:
        _stop_owned_work(
            transaction,
            row["active_id"],
            row["active_kind"],
            AGENT_STOPPED_REASON,
            stopped_at,
        )
        return None
    return transaction.execute(
        "SELECT active_id, active_kind, started_at, heartbeat_at "
        "FROM work_coordination WHERE id = 1"
    ).fetchone()


def _reserve_work(
    transaction: DatabaseTransaction, kind: str, work_id: str, now: datetime
) -> None:
    active = _release_expired_work(transaction, now)
    if active and active.get("active_id"):
        raise HTTPException(409, _active_work_detail(transaction, active))
    timestamp = now.isoformat()
    result = transaction.execute(
        "UPDATE work_coordination SET active_id = ?, active_kind = ?, "
        "started_at = ?, heartbeat_at = ? WHERE id = 1 AND active_id IS NULL",
        (work_id, kind, timestamp, timestamp),
    )
    if result.rowcount != 1:
        active = transaction.execute(
            "SELECT active_id, active_kind FROM work_coordination WHERE id = 1"
        ).fetchone()
        raise HTTPException(
            409,
            _active_work_detail(transaction, active or {})
            if active and active.get("active_id")
            else "Another work item is starting",
        )


def _release_work(
    transaction: DatabaseTransaction, work_id: str, kind: str | None = None
) -> None:
    if kind:
        transaction.execute(
            "UPDATE work_coordination SET active_id = NULL, active_kind = NULL, "
            "started_at = NULL, heartbeat_at = NULL "
            "WHERE id = 1 AND active_id = ? AND active_kind = ?",
            (work_id, kind),
        )
    else:
        transaction.execute(
            "UPDATE work_coordination SET active_id = NULL, active_kind = NULL, "
            "started_at = NULL, heartbeat_at = NULL WHERE id = 1 AND active_id = ?",
            (work_id,),
        )


def _release_work_after_definite_failure(work_id: str, kind: str) -> None:
    with DB_LOCK, DB.transaction() as transaction:
        _stop_owned_work(
            transaction,
            work_id,
            kind,
            "The agent did not accept this work",
            datetime.now(UTC).isoformat(),
        )
        _release_work(transaction, work_id, kind)


def save(claim: dict) -> None:
    """Persist a changed claim record."""
    with DB_LOCK:
        DB.execute(
            "UPDATE claims SET payload = ? WHERE id = ?",
            (json.dumps(claim), claim["claim_id"]),
        )
        DB.commit()


def get_claim(claim_id: str) -> dict:
    """Return a claim or raise a not-found error."""
    with DB_LOCK:
        row = DB.execute(
            "SELECT payload FROM claims WHERE id = ?", (claim_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(404, "Claim not found")
    return json.loads(row["payload"])


def begin_review(claim_id: str) -> dict:
    """Atomically take a waiting or sent-back claim for agent review."""
    with CLAIM_LOCK, DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM claims WHERE id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Claim not found")
        stored_payload = row["payload"]
        claim = json.loads(stored_payload)
        if claim["status"] not in {"waiting", "sent_back"}:
            raise HTTPException(409, "Claim is not waiting to be taken")
        was_sent_back = claim["status"] == "sent_back"
        claim["status"] = "in_progress"
        claim.setdefault("thread_id", str(uuid.uuid4()))
        claim.setdefault("configuration", configuration_for_run())
        add_activity(
            claim,
            activity_record(
                "status",
                "UnderCover Agent",
                "Agent resumed the sent-back claim."
                if was_sent_back
                else "Agent review started.",
            ),
        )
        updated = transaction.execute(
            "UPDATE claims SET payload = ? WHERE id = ? AND payload = ?",
            (json.dumps(claim), claim_id, stored_payload),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "Claim is not waiting to be taken")
        return claim


class Decision(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(ge=0)
    reason: str
    section: str
    decided_by: str

    @field_validator("reason")
    @classmethod
    def explain_in_two_or_three_sentences(cls, value: str) -> str:
        """Require a concise decision explanation."""
        if not value.strip():
            raise ValueError("Claims manual section 14 requires a reason")
        if value.lower().startswith("security check:"):
            return value
        if (
            not MIN_REASON_SENTENCES
            <= len([part for part in re.split(r"(?<=[.!?])\s+", value.strip()) if part])
            <= MAX_REASON_SENTENCES
        ):
            raise ValueError(
                "Claims manual section 14 requires a reason in two or three sentences"
            )
        if re.search(r"section\s+\d+", value, re.IGNORECASE) is None:
            raise ValueError(
                "Claims manual section 14 requires a cited section in reason"
            )
        return value

    @field_validator("section")
    @classmethod
    def require_section(cls, value: str) -> str:
        """Require the policy or manual sections that support the decision."""
        if not value.strip():
            raise ValueError("Claims manual section 14 requires a section")
        return value

    @field_validator("decided_by")
    @classmethod
    def require_maker(cls, value: str) -> str:
        """Require the actor or system that made the decision."""
        if not value.strip():
            raise ValueError("Claims manual section 14 requires a decision maker")
        return value


class Progress(BaseModel):
    message: str = Field(min_length=1)


class SendBackRequest(BaseModel):
    note: str = Field(min_length=1, max_length=1000)

    @field_validator("note")
    @classmethod
    def require_note(cls, value: str) -> str:
        """Require meaningful handler guidance for another agent review."""
        if not value.strip():
            raise ValueError("A note is required to send a claim back")
        return value.strip()


class ClaimActivity(BaseModel):
    kind: Literal["tool_call", "lookup", "memory_search", "memory_save", "refusal"]
    name: str = Field(min_length=1)
    message: str = Field(min_length=1)
    details: dict[str, Any]
    sources: list[dict[str, str]]


class Amount(BaseModel):
    amount: float = Field(ge=0)


class GatewayRefusalRequest(BaseModel):
    reason: str = Field(min_length=1)


class PayoutRequest(BaseModel):
    policy_id: str
    benefit: Benefit
    lines: list[Line]
    paid_by_others: float = Field(ge=0)


class ClaimPayoutRequest(BaseModel):
    benefit: Benefit
    lines: list[Line]
    paid_by_others: float = Field(ge=0)


class RunItem(BaseModel):
    claim_id: str
    description: str


class RunPlan(BaseModel):
    items: list[RunItem]
    concurrency: int = Field(ge=1, le=25)


class RunItemUpdate(BaseModel):
    status: Literal["to_do", "in_progress", "done", "handler", "stopped"]


class StopRequest(BaseModel):
    reason: str = Field(min_length=1)


class ModelUsage(BaseModel):
    claim_id: str
    run_id: str | None
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost: float = Field(ge=0)
    seconds: float = Field(ge=0)


class DispatchStart(BaseModel):
    concurrency: int = Field(ge=1, le=25)


class EvaluationStart(BaseModel):
    dataset: Literal["queue", "held_out"]
    size: Literal["whole", "tiny"]
    concurrency: int = Field(ge=1, le=25)


class ImprovementEvaluationStart(BaseModel):
    dataset: Literal["queue", "held_out"]
    size: Literal["whole", "tiny"]
    concurrency: int = Field(ge=1, le=25)
    configuration_version: int = Field(ge=1)


class ImprovementEstimate(BaseModel):
    dataset: Literal["queue", "held_out"]
    configuration_version: int = Field(ge=1)
    count: int = Field(ge=1, le=3)


class ImprovementClaimBudget(BaseModel):
    action: Literal["reserve", "release"]
    run_id: str
    claim_id: str
    configuration_version: int = Field(ge=1)


class ImprovementConfigurationProposal(BaseModel):
    instructions: str = Field(min_length=1)
    model: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class ImprovementRecipeProposal(BaseModel):
    recipe: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class ImprovementObjectives(BaseModel):
    """Minimum acceptable held-out performance."""

    accuracy: float = Field(ge=0, le=1)
    grade: float = Field(ge=0, le=3)


class ImprovementThresholds(BaseModel):
    """Noise or regression tolerance for each tracked measure."""

    accuracy: float = Field(ge=0, le=1)
    grade: float = Field(ge=0, le=3)
    cost_per_claim: float = Field(ge=0)
    seconds_per_claim: float = Field(ge=0)


class SettingUpdate(BaseModel):
    approval_limit: float = Field(gt=0)
    objectives: ImprovementObjectives
    noise: ImprovementThresholds
    tolerance: ImprovementThresholds
    round_spend_limit: float = Field(gt=0)
    evaluation_concurrency: int = Field(ge=1, le=25)


class ClaimConfiguration(BaseModel):
    configuration: dict


class ImprovementDecision(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=1, max_length=2000)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Seed local databases on server startup, but never during Lambda startup."""
    if not os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        seed(reset=False)
    yield


load_reference_data()
app = FastAPI(title="UnderCover", lifespan=lifespan)


@app.post("/api/claims/{claim_id}/resume-start", operation_id="start_claim_resume")
def start_claim_resume(claim_id: str) -> dict:
    """Mark a sent-back or signed-off claim as actively resumed by the agent."""
    now = datetime.now(UTC)
    timestamp = now.isoformat()
    with CLAIM_LOCK, DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM claims WHERE id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Claim not found")
        stored_payload = row["payload"]
        claim = json.loads(stored_payload)
        previous_heartbeat = claim.get("resume_heartbeat_at") or claim.get(
            "resume_started_at"
        )
        if previous_heartbeat and datetime.fromisoformat(previous_heartbeat) > (
            now - timedelta(seconds=WORK_EXPIRY_SECONDS)
        ):
            raise HTTPException(409, "Claim resume is already active")
        if claim.get("status") == "sent_back":
            claim["status"] = "in_progress"
            claim.setdefault("thread_id", str(uuid.uuid4()))
            claim.setdefault("configuration", configuration_for_run())
            add_activity(
                claim,
                activity_record(
                    "status",
                    "UnderCover Agent",
                    "Agent resumed the sent-back claim.",
                ),
            )
        elif not (
            claim.get("status") == "decided"
            and claim.get("signed_off")
            and claim.get("paid_amount") is not None
        ):
            raise HTTPException(409, "Claim is not waiting for handler review")
        claim["resume_started_at"] = timestamp
        claim["resume_heartbeat_at"] = timestamp
        if previous_heartbeat:
            add_activity(
                claim,
                activity_record(
                    "status",
                    "UnderCover Agent",
                    f"Resumed work after a stale lease: {AGENT_STOPPED_REASON}.",
                ),
            )
        updated = transaction.execute(
            "UPDATE claims SET payload = ? WHERE id = ? AND payload = ?",
            (json.dumps(claim), claim_id, stored_payload),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "Claim resume is already active")
        return claim


@app.post("/api/claims/{claim_id}/heartbeat", operation_id="heartbeat_claim_resume")
def heartbeat_claim_resume(claim_id: str) -> dict[str, str]:
    """Refresh the lease for one resumed claim thread."""
    with CLAIM_LOCK, DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM claims WHERE id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Claim not found")
        stored_payload = row["payload"]
        claim = json.loads(stored_payload)
        if not claim.get("resume_started_at"):
            raise HTTPException(409, "Claim resume is no longer active")
        claim["resume_heartbeat_at"] = datetime.now(UTC).isoformat()
        updated = transaction.execute(
            "UPDATE claims SET payload = ? WHERE id = ? AND payload = ?",
            (json.dumps(claim), claim_id, stored_payload),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "Claim resume is no longer active")
    return {"status": "recorded"}


@app.post("/api/claims/{claim_id}/resume-stop", operation_id="stop_claim_resume")
def stop_claim_resume(claim_id: str) -> dict[str, str]:
    """Clear the lease after one resumed claim thread finishes."""
    with CLAIM_LOCK, DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM claims WHERE id = ?", (claim_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Claim not found")
        stored_payload = row["payload"]
        claim = json.loads(stored_payload)
        claim.pop("resume_started_at", None)
        claim.pop("resume_heartbeat_at", None)
        updated = transaction.execute(
            "UPDATE claims SET payload = ? WHERE id = ? AND payload = ?",
            (json.dumps(claim), claim_id, stored_payload),
        )
        if updated.rowcount != 1:
            raise HTTPException(409, "Claim resume changed during completion")
    return {"status": "recorded"}


def get_handler(email: Annotated[str, Depends(verify_supabase_token)]) -> dict:
    """Resolve a verified Supabase email to a seeded UnderCover handler."""
    row = DB.execute(
        "SELECT payload FROM handlers WHERE email = ?", (email,)
    ).fetchone()
    if row is None:
        raise HTTPException(403, "Your account is not an UnderCover handler")
    return json.loads(row["payload"])


AGENT_ONLY_ROUTES = {
    ("GET", "/api/recipes/current"),
    ("GET", "/api/service/improvements/{round_id}"),
    ("GET", "/api/service/improvements/{round_id}/work"),
    ("GET", "/api/runs/{run_id}/work"),
    ("POST", "/api/improvements/{round_id}/heartbeat"),
    ("POST", "/api/improvements/{round_id}/state"),
    ("POST", "/api/improvements/{round_id}/configuration"),
    ("POST", "/api/improvements/{round_id}/recipe"),
    ("POST", "/api/improvements/{round_id}/evaluations"),
    ("POST", "/api/improvements/{round_id}/estimate"),
    ("POST", "/api/improvements/{round_id}/claim-budget"),
    ("POST", "/api/improvements/{round_id}/verdict"),
    ("POST", "/api/improvements/{round_id}/context"),
    ("POST", "/api/payout"),
    ("POST", "/api/claims/{claim_id}/payout"),
    ("POST", "/api/claims/{claim_id}/start"),
    ("POST", "/api/claims/{claim_id}/resume-start"),
    ("POST", "/api/claims/{claim_id}/heartbeat"),
    ("POST", "/api/claims/{claim_id}/resume-stop"),
    ("POST", "/api/claims/{claim_id}/configuration"),
    ("POST", "/api/claims/{claim_id}/activity"),
    ("POST", "/api/claims/{claim_id}/progress"),
    ("POST", "/api/claims/{claim_id}/decision"),
    ("POST", "/api/claims/{claim_id}/pay"),
    ("POST", "/api/claims/{claim_id}/gateway-refusal"),
    ("POST", "/api/claims/{claim_id}/evidence"),
    ("POST", "/api/claims/{claim_id}/retry"),
    ("POST", "/api/model-usage"),
    ("POST", "/api/runs"),
    ("POST", "/api/runs/{run_id}/items/{claim_id}"),
    ("POST", "/api/runs/{run_id}/items"),
    ("POST", "/api/runs/{run_id}/complete"),
    ("POST", "/api/runs/{run_id}/heartbeat"),
    ("POST", "/api/runs/{run_id}/stop"),
    ("POST", "/api/evaluations/create"),
    ("POST", "/api/evaluations/{evaluation_id}/clear"),
}
SHARED_READ_ROUTES = {
    ("GET", "/api/claims"),
    ("GET", "/api/claims/{claim_id}"),
    ("GET", "/api/policies/{policy_id}"),
    ("GET", "/api/customers/{customer_id}/claims"),
    ("GET", "/api/runs/{run_id}"),
    ("GET", "/api/evaluations/{evaluation_id}"),
    ("GET", "/api/evaluations/{evaluation_id}/claims"),
    ("GET", "/api/agent/openapi.json"),
}


def _path_matches_template(path: str, template: str) -> bool:
    """Match a FastAPI route template without depending on route internals."""
    pattern = "/".join(
        "[^/]+" if part.startswith("{") and part.endswith("}") else re.escape(part)
        for part in template.split("/")
    )
    return re.fullmatch(pattern, path) is not None


def _api_key_matches(candidate: str | None) -> bool:
    """Compare an agent key without leaking how many characters matched."""
    expected = os.getenv("UNDERCOVER_API_KEY")
    return bool(expected and candidate and secrets.compare_digest(expected, candidate))


def _request_has_handler(request: Request) -> bool:
    """Verify the handler or use the app's handler dependency override in tests."""
    override = request.app.dependency_overrides.get(get_handler)
    try:
        if override is not None:
            override()
        else:
            email = verify_supabase_token(request.headers.get("authorization"))
            get_handler(email)
    except HTTPException:
        return False
    return True


@app.middleware("http")
async def protect_api(request: Request, call_next):
    """Enforce agent-key and handler access rules before API operations run."""
    if request.url.path == "/api/health" and request.method == "GET":
        return await call_next(request)
    path = request.url.path
    if not path.startswith("/api/") or not any(
        route.path.startswith("/api/") and _path_matches_template(path, route.path)
        for route in request.app.routes
    ):
        return await call_next(request)
    agent_only = any(
        method == request.method and _path_matches_template(path, template)
        for method, template in AGENT_ONLY_ROUTES
    )
    shared_read = any(
        method == request.method and _path_matches_template(path, template)
        for method, template in SHARED_READ_ROUTES
    )
    has_key = _api_key_matches(request.headers.get("x-api-key"))
    if agent_only:
        if not has_key:
            return JSONResponse(
                {"detail": "A valid agent API key is required"}, status_code=401
            )
    elif shared_read:
        if not has_key and not _request_has_handler(request):
            return JSONResponse(
                {"detail": "Sign in or provide a valid agent API key"}, status_code=401
            )
    elif not _request_has_handler(request):
        return JSONResponse({"detail": "Sign in to continue"}, status_code=401)
    return await call_next(request)


def approval_limit() -> float:
    """Return the current payout approval limit setting."""
    row = DB.execute("SELECT payload FROM improvement_settings WHERE id = 1").fetchone()
    return (
        json.loads(row["payload"])["approval_limit"]
        if row
        else COMPANY["payout_approval_limit"]
    )


def current_configuration() -> dict:
    """Read the assigned configuration with the seeded documents appended."""
    state = DB.execute(
        "SELECT current_version FROM configuration_state WHERE id = 1"
    ).fetchone()
    version = state["current_version"] if state else 1
    row = DB.execute(
        "SELECT payload FROM configuration_versions WHERE version = ?", (version,)
    ).fetchone()
    if row is None:
        raise RuntimeError("The current configuration version is missing")
    configuration = json.loads(row["payload"])
    documents = {
        row["name"]: row["content"]
        for row in DB.execute("SELECT name, content FROM documents")
    }
    if set(documents) != {"policy_wording", "claims_manual"}:
        raise RuntimeError("The policy wording and claims manual have not been seeded")
    return {
        **configuration,
        "instructions": "\n\n".join(
            [
                configuration["instructions"],
                documents["policy_wording"],
                documents["claims_manual"],
            ]
        ),
    }


def configuration_for_run() -> dict:
    """Apply the free-model override to a run's immutable configuration snapshot."""
    configuration = current_configuration()
    model_name = os.getenv("MODEL_NAME")
    if model_name:
        configuration = {
            **configuration,
            "model": model_name,
            "reasoning_effort": "default",
        }
    return configuration


def current_recipe() -> dict:
    """Read the recipe version currently assigned to new rounds."""
    state = DB.execute(
        "SELECT current_version FROM recipe_state WHERE id = 1"
    ).fetchone()
    version = state["current_version"] if state else 1
    row = DB.execute(
        "SELECT payload FROM recipe_versions WHERE version = ?", (version,)
    ).fetchone()
    if row is None:
        raise RuntimeError("The current recipe version is missing")
    return json.loads(row["payload"])


@app.get("/api/recipes", operation_id="list_recipes")
def list_recipes(handler: Annotated[dict, Depends(get_handler)]) -> dict:
    """List immutable improver recipe versions with readable unified diffs."""
    versions = [
        json.loads(row["payload"])
        for row in DB.execute("SELECT payload FROM recipe_versions ORDER BY version")
    ]
    for index, recipe in enumerate(versions):
        previous = versions[index - 1]["recipe"].splitlines() if index else []
        recipe["diff"] = "\n".join(
            difflib.unified_diff(
                previous,
                recipe["recipe"].splitlines(),
                fromfile=f"recipe-v{recipe['version'] - 1}",
                tofile=f"recipe-v{recipe['version']}",
                lineterm="",
            )
        )
    return {"current_version": current_recipe()["version"], "versions": versions}


def estimate_round_evaluation(
    round_record: dict, dataset: str, configuration_version: int, count: int
) -> dict:
    """Estimate evaluation spend from historical model cost and allowed-model prices."""
    config_row = DB.execute(
        "SELECT payload FROM configuration_versions WHERE version = ?",
        (configuration_version,),
    ).fetchone()
    if config_row is None:
        raise HTTPException(404, "Configuration version not found")
    configuration = json.loads(config_row["payload"])
    models = json.loads(
        (ROOT / "data" / "claim_agent_models.json").read_text(encoding="utf-8")
    )
    proposed_model = configuration["model"]
    price = models.get(proposed_model)
    if os.getenv("MODEL_NAME"):
        price = {
            "input_price_per_million": 0,
            "output_price_per_million": 0,
        }
    if price is None:
        raise HTTPException(422, "The configuration model is not allowed")
    answer_count = DB.execute(
        "SELECT COUNT(*) AS count FROM answer_key WHERE dataset = ?", (dataset,)
    ).fetchone()
    claim_count = answer_count["count"] if answer_count else 0
    history = DB.execute(
        "SELECT run_id, SUM(cost) AS cost, COUNT(DISTINCT claim_id) AS claims "
        "FROM model_usage WHERE run_id IS NOT NULL GROUP BY run_id"
    )
    run_models = {
        run["run_id"]: run.get("model")
        for row in DB.execute("SELECT payload FROM runs")
        if (run := json.loads(row["payload"]))
    }
    observed: dict[str, float] = {}
    for row in history:
        model_name = run_models.get(row["run_id"])
        if model_name and row["claims"]:
            observed[model_name] = max(
                observed.get(model_name, 0), row["cost"] / row["claims"]
            )
    if proposed_model in observed:
        per_claim = observed[proposed_model]
    else:
        current = current_configuration()["model"]
        per_claim = observed.get(current, 0)
        current_price = models.get(current, price)
        input_ratio = price["input_price_per_million"] / max(
            current_price["input_price_per_million"], 1e-9
        )
        output_ratio = price["output_price_per_million"] / max(
            current_price["output_price_per_million"], 1e-9
        )
        per_claim *= max(input_ratio, output_ratio)
    estimated = claim_count * per_claim * count
    spent = improvement_round_cost(round_record)
    round_record["cost"] = spent
    reserved = sum(round_record.get("reservations", {}).values())
    left = max(0, round_record["settings"]["round_spend_limit"] - spent - reserved)
    return {
        "claims_per_evaluation": claim_count,
        "cost_per_claim": per_claim,
        "estimated_cost": estimated,
        "budget_left": left,
        "affordable": estimated <= left,
    }


def read_improvement_round(round_id: str) -> dict | None:
    """Load one durable improvement round."""
    row = DB.execute(
        "SELECT payload FROM improvement_rounds WHERE id = ?", (round_id,)
    ).fetchone()
    if row is None:
        raise RuntimeError("Improvement settings have not been seeded")
    return json.loads(row["payload"]) if row else None


def improvement_round_cost(round_record: dict, database: Any = DB) -> float:
    """Sum the improver, claim-agent and judge spend for one round."""
    run_ids = [item["run_id"] for item in round_record.get("evaluation_runs", [])]
    usage = sum(
        row["cost"]
        for row in database.execute("SELECT run_id, cost FROM model_usage")
        if row["run_id"] == round_record["round_id"] or row["run_id"] in run_ids
    )
    judge_cost = sum(
        json.loads(row["payload"]).get("judge_cost", 0)
        for run_id in run_ids
        for row in database.execute(
            "SELECT payload FROM evaluation_grades WHERE evaluation_id = ?",
            (run_id,),
        )
    )
    return float(usage) + judge_cost


def save_improvement_round(round_record: dict) -> dict:
    """Persist an improvement round snapshot with its current measured spend."""
    round_record["cost"] = improvement_round_cost(round_record)
    DB.execute(
        "INSERT INTO improvement_rounds VALUES (?, ?) "
        "ON CONFLICT(id) DO UPDATE SET payload = excluded.payload",
        (round_record["round_id"], json.dumps(round_record)),
    )
    return round_record


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/auth/me", operation_id="get_signed_in_handler")
def signed_in_handler(handler: Annotated[dict, Depends(get_handler)]) -> dict:
    """Read the signed-in handler's profile and permissions."""
    return handler


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[dict]:
    """List claims in queue order."""
    with DB_LOCK:
        return [
            claim
            for claim in (
                json.loads(row[0])
                for row in DB.execute("SELECT payload FROM claims ORDER BY id")
            )
            if not claim.get("evaluation_id")
        ]


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def claim_detail(claim_id: str) -> dict:
    """Read the claim and its policy context."""
    ensure_plan_rules()
    claim = get_claim(claim_id)
    policy = POLICIES[claim["policy_id"]]
    return {
        **claim,
        "policy": policy,
        "customer": CUSTOMERS[claim["customer_id"]],
        "plan": PLANS[policy["plan"]],
    }


@app.get("/api/policies/{policy_id}", operation_id="get_policy")
def read_policy(policy_id: str) -> dict:
    """Read a policy and its plan."""
    ensure_plan_rules()
    policy = POLICIES.get(policy_id)
    if policy is None:
        raise HTTPException(404, "Policy not found")
    return {"policy": policy, "plan": PLANS[policy["plan"]]}


@app.get("/api/customers/{customer_id}/claims", operation_id="get_claim_history")
def claim_history(customer_id: str) -> dict:
    """Read a customer's name, tenure and earlier claims."""
    customer = CUSTOMERS.get(customer_id)
    if customer is None:
        raise HTTPException(404, "Customer not found")
    return {
        "customer_id": customer_id,
        "name": customer["name"],
        "customer_since": customer["customer_since"],
        "previous_claims": customer.get("previous_claims", []),
    }


AGENT_OPERATION_IDS = {
    "get_claim",
    "get_policy",
    "get_claim_history",
    "calculate_payout",
    "record_decision",
    "pay_claim",
}


@app.get("/api/agent/openapi.json", operation_id="get_agent_openapi")
def agent_openapi() -> dict:
    """Return the claim agent's limited OpenAPI document."""
    document = app.openapi()
    agent_paths = {}
    for path, path_item in document["paths"].items():
        operations = {
            method: operation
            for method, operation in path_item.items()
            if isinstance(operation, dict)
            and operation.get("operationId") in AGENT_OPERATION_IDS
        }
        if operations:
            agent_paths[path] = operations
    return {
        "openapi": document["openapi"],
        "info": document["info"],
        "paths": agent_paths,
        "components": document.get("components", {}),
    }


@app.get("/api/instructions", operation_id="get_instructions")
def instructions(handler: Annotated[dict, Depends(get_handler)]) -> dict[str, str]:
    """Read the claim worker instructions."""
    return {"claim_instructions": current_configuration()["instructions"]}


@app.get("/api/configuration/current", operation_id="get_current_configuration")
def read_current_configuration(
    handler: Annotated[dict, Depends(get_handler)],
) -> dict:
    """Read the current claim-agent configuration without evaluation scores."""
    return current_configuration()


@app.get("/api/configuration", operation_id="list_configurations")
def list_configurations(handler: Annotated[dict, Depends(get_handler)]) -> dict:
    """List configuration versions, their diffs and held-out evaluations."""
    rows = list(
        DB.execute("SELECT payload FROM configuration_versions ORDER BY version")
    )
    versions = [json.loads(row["payload"]) for row in rows]
    runs = [
        json.loads(row["payload"])
        for row in DB.execute("SELECT payload FROM runs ORDER BY created_at")
    ]
    for index, version in enumerate(versions):
        previous = versions[index - 1] if index else version
        version["diff"] = "\n".join(
            difflib.unified_diff(
                previous["instructions"].splitlines(),
                version["instructions"].splitlines(),
                fromfile=f"version-{previous['version']}",
                tofile=f"version-{version['version']}",
                lineterm="",
            )
        )
        version["held_out_scores"] = [
            score_evaluation(run)["metrics"]
            for run in runs
            if run.get("run_type") == "evaluation"
            and run.get("dataset") == "held_out"
            and run.get("size") == "whole"
            and run.get("round_id")
            and run.get("configuration_version") == version["version"]
        ]
    return {
        "current_version": current_configuration()["version"],
        "versions": versions,
    }


@app.get("/api/settings", operation_id="get_settings")
def read_settings(handler: Annotated[dict, Depends(get_handler)]) -> dict:
    """Read current platform settings and the fixed claim-agent model catalog."""
    row = DB.execute(
        "SELECT payload, changed_by, changed_at FROM improvement_settings WHERE id = 1"
    ).fetchone()
    if row is None:
        raise RuntimeError("Improvement settings have not been seeded")
    settings = json.loads(row["payload"])
    settings["changed_by"] = row["changed_by"]
    settings["changed_at"] = row["changed_at"]
    settings["models_allowed"] = json.loads(
        (ROOT / "data" / "claim_agent_models.json").read_text(encoding="utf-8")
    )
    return settings


@app.get("/api/settings/history", operation_id="list_setting_history")
def list_setting_history(handler: Annotated[dict, Depends(get_handler)]) -> list[dict]:
    """List setting changes with the handler and timestamp for each change."""
    return [
        {
            "settings": json.loads(row["payload"]),
            "changed_by": row["changed_by"],
            "changed_at": row["changed_at"],
        }
        for row in DB.execute(
            "SELECT payload, changed_by, changed_at FROM setting_history "
            "ORDER BY changed_at DESC"
        )
    ]


@app.put("/api/settings", operation_id="update_settings")
def update_settings(
    update: SettingUpdate, handler: Annotated[dict, Depends(get_handler)]
) -> dict:
    """Save improvement settings after a senior handler confirms the change."""
    if not handler["can_approve_over_limit"]:
        raise HTTPException(403, "Only a senior handler can change settings")
    settings = update.model_dump()
    changed_at = datetime.now(UTC).isoformat()
    DB.execute(
        "UPDATE improvement_settings SET payload = ?, changed_by = ?, changed_at = ? "
        "WHERE id = 1",
        (json.dumps(settings), handler["name"], changed_at),
    )
    DB.execute(
        "INSERT INTO setting_history VALUES (?, ?, ?, ?)",
        (str(uuid.uuid4()), json.dumps(settings), handler["name"], changed_at),
    )
    return {**settings, "changed_by": handler["name"], "changed_at": changed_at}


@app.get("/api/improvements", operation_id="list_improvements")
def list_improvements(handler: Annotated[dict, Depends(get_handler)]) -> list[dict]:
    """List saved improvement rounds newest first."""
    return [
        json.loads(row["payload"])
        for row in sorted(
            DB.execute("SELECT payload FROM improvement_rounds"),
            key=lambda item: json.loads(item["payload"]).get("created_at", ""),
            reverse=True,
        )
    ]


@app.get("/api/recipes/current", operation_id="get_current_recipe")
def read_current_recipe() -> dict:
    """Read the current improver recipe for the agent service."""
    return current_recipe()


@app.get("/api/improvements/{round_id}", operation_id="get_improvement")
def get_improvement(
    round_id: str, handler: Annotated[dict, Depends(get_handler)]
) -> dict:
    """Read one improvement round and its current proposal."""
    round_record = read_improvement_round(round_id)
    if round_record is None:
        raise HTTPException(404, "Improvement round not found")
    return round_record


@app.get("/api/service/improvements/{round_id}", operation_id="get_service_improvement")
def get_service_improvement(round_id: str) -> dict:
    """Read persisted round state for the internal agent service."""
    round_record = read_improvement_round(round_id)
    if round_record is None:
        raise HTTPException(404, "Improvement round not found")
    return round_record


@app.get(
    "/api/service/improvements/{round_id}/work",
    operation_id="get_coordinated_service_improvement",
)
def get_coordinated_service_improvement(round_id: str) -> dict:
    """Read a round only while its app-owned coordination lease is active."""
    record = read_improvement_round(round_id)
    if record is None:
        raise HTTPException(404, "Improvement round not found")
    active = DB.execute(
        "SELECT active_id, active_kind FROM work_coordination WHERE id = 1"
    ).fetchone()
    if (
        not active
        or active.get("active_id") != round_id
        or active.get("active_kind") != "round"
        or record.get("status") not in ("starting", "working")
    ):
        raise HTTPException(409, "Improvement round is not open for work")
    return record


@app.post("/api/improvements/start", operation_id="start_improvement")
def start_improvement(handler: Annotated[dict, Depends(get_handler)]) -> dict:
    """Create an improvement round before asking the agent app to work it."""
    if not handler["can_approve_over_limit"]:
        raise HTTPException(403, "Only a senior handler can start an improvement round")
    settings_row = DB.execute(
        "SELECT payload FROM improvement_settings WHERE id = 1"
    ).fetchone()
    if settings_row is None:
        raise RuntimeError("Improvement settings have not been seeded")
    now = datetime.now(UTC)
    record = {
        "round_id": str(uuid.uuid4()),
        "thread_id": str(uuid.uuid4()),
        "status": "starting",
        "stage": "baseline",
        "created_at": now.isoformat(),
        "started_by": handler["name"],
        "configuration_version": current_configuration()["version"],
        "recipe_version": current_recipe()["version"],
        "settings": json.loads(settings_row["payload"]),
        "proposal": None,
        "cost": 0.0,
        "history": [],
    }
    with DB_LOCK, DB.transaction() as transaction:
        _reserve_work(transaction, "round", record["round_id"], now)
        transaction.execute(
            "INSERT INTO improvement_rounds VALUES (?, ?)",
            (record["round_id"], json.dumps(record)),
        )
    _invoke_created_work(
        {"operation": "work_round", "round_id": record["round_id"]},
        record["round_id"],
        "round",
        "improvement round",
    )
    return record


@app.post("/api/improvements/{round_id}/state", operation_id="save_improvement_state")
def save_improvement_state(round_id: str, update: dict) -> dict:
    """Save progress and release coordination when review or terminal work waits."""
    with DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM improvement_rounds WHERE id = ?", (round_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Improvement round not found")
        record = json.loads(row["payload"])
        if record.get("stop_requested") or record.get("status") in (
            "stopped",
            "stopping",
        ):
            terminal_status = update.get("status")
            if terminal_status not in ("stopped", "complete"):
                raise HTTPException(409, "This improvement round has been stopped")
            record["status"] = (
                "complete"
                if terminal_status == "complete" and record.get("verdict_reached")
                else "stopped"
            )
            record["updated_at"] = datetime.now(UTC).isoformat()
        else:
            record.update(update)
            record["updated_at"] = datetime.now(UTC).isoformat()
        record["cost"] = improvement_round_cost(record, transaction)
        _write_round(transaction, record)
        if record.get("status") in (
            "awaiting_approval",
            "awaiting_recipe_approval",
            "complete",
            "stopped",
            "failed",
        ):
            _release_work(transaction, round_id, "round")
    return record


@app.post("/api/improvements/{round_id}/heartbeat", operation_id="heartbeat_round")
def heartbeat_round(round_id: str) -> dict[str, str]:
    """Refresh the active improvement round's app-owned lease."""
    now = datetime.now(UTC).isoformat()
    with DB_LOCK, DB.transaction() as transaction:
        result = transaction.execute(
            "UPDATE work_coordination SET heartbeat_at = ? "
            "WHERE id = 1 AND active_id = ? AND active_kind = 'round'",
            (now, round_id),
        )
        if result.rowcount != 1:
            raise HTTPException(409, "This improvement round is no longer active")
    return {"status": "recorded"}


@app.post(
    "/api/improvements/{round_id}/decision", operation_id="decide_improvement_proposal"
)
def decide_improvement_proposal(
    round_id: str,
    decision: ImprovementDecision,
    handler: Annotated[dict, Depends(get_handler)],
) -> dict:
    """Record a handler review, then ask the agent to carry the round forward."""
    if not handler["can_approve_over_limit"]:
        raise HTTPException(
            403, "Only a senior handler can review improvement proposals"
        )
    now = datetime.now(UTC)
    with DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM improvement_rounds WHERE id = ?", (round_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Improvement round not found")
        record = json.loads(row["payload"])
        if record.get("status") not in (
            "awaiting_approval",
            "awaiting_recipe_approval",
        ):
            raise HTTPException(409, "This round has no proposal waiting for review")
        proposal_id = record.get("proposal_id") or str(uuid.uuid4())
        _reserve_work(transaction, "round", round_id, now)
        review = {
            "proposal_id": proposal_id,
            "decision": decision.decision,
            "reason": decision.reason,
            "handler": handler["name"],
            "at": now.isoformat(),
        }
        record["proposal_id"] = proposal_id
        record["proposal_review"] = review
        record["review_handler"] = handler["name"]
        record["status"] = "working"
        record.setdefault("history", []).append(
            {
                "type": decision.decision,
                "reason": decision.reason,
                "handler": handler["name"],
                "at": review["at"],
                "proposal_id": proposal_id,
            }
        )
        _write_round(transaction, record)
    try:
        response = invoke_agent(
            {
                "operation": "carry_round_on",
                "round_id": round_id,
                "proposal_id": proposal_id,
            }
        )
    except AgentUnavailable as error:
        _clear_round_review(round_id, proposal_id)
        raise HTTPException(503, "The agent service is unavailable") from error
    except AgentRefused as error:
        _clear_round_review(round_id, proposal_id)
        raise HTTPException(409, str(error)) from error
    except AgentOutcomeUnknown as error:
        raise HTTPException(
            504, "The round may still be running; reload the page to check its status"
        ) from error
    except (AgentRejected, AgentCallError) as error:
        _clear_round_review(round_id, proposal_id)
        raise HTTPException(
            502, "The agent service could not resume the round"
        ) from error
    return response


def _clear_round_review(round_id: str, proposal_id: str) -> None:
    """Undo a review only when the agent definitely did not take it."""
    with DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM improvement_rounds WHERE id = ?", (round_id,)
        ).fetchone()
        if row:
            record = json.loads(row["payload"])
            review = record.get("proposal_review", {})
            if review.get("proposal_id") == proposal_id:
                record["status"] = (
                    "awaiting_recipe_approval"
                    if record.get("proposal", {}).get("type") == "propose_recipe"
                    else "awaiting_approval"
                )
                record.pop("proposal_review", None)
                record.pop("review_handler", None)
                record["history"] = [
                    item
                    for item in record.get("history", [])
                    if item.get("proposal_id") != proposal_id
                ]
                _write_round(transaction, record)
        _release_work(transaction, round_id, "round")


@app.post("/api/improvements/{round_id}/stop", operation_id="stop_improvement")
def stop_improvement(
    round_id: str, handler: Annotated[dict, Depends(get_handler)]
) -> dict:
    """Stop an open round and its active evaluation in one transaction."""
    if not handler["can_approve_over_limit"]:
        raise HTTPException(403, "Only a senior handler can stop an improvement round")
    now = datetime.now(UTC)
    record = None
    with DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM improvement_rounds WHERE id = ?", (round_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Improvement round not found")
        record = json.loads(row["payload"])
        if record.get("status") in ("complete", "stopped", "failed"):
            raise HTTPException(409, "This improvement round is already closed")
        reason = f"Stopped by {handler['name']}."
        record.update(
            status="stopped",
            stop_requested=True,
            stop_reason=reason,
            updated_at=now.isoformat(),
        )
        record.setdefault("history", []).append(
            {"type": "stopped", "handler": handler["name"], "at": now.isoformat()}
        )
        _write_round(transaction, record)
        for evaluation in record.get("evaluation_runs", []):
            run_row = transaction.execute(
                "SELECT payload FROM runs WHERE id = ?", (evaluation["run_id"],)
            ).fetchone()
            if run_row:
                run = json.loads(run_row["payload"])
                if run.get("status") == "in_progress":
                    run.update(
                        status="stopped",
                        stop_reason=reason,
                        completed_at=now.isoformat(),
                    )
                    _write_run(transaction, run)
                    RUNS[run["run_id"]] = run
        _release_work(transaction, round_id, "round")
    return record


@app.post(
    "/api/improvements/{round_id}/configuration",
    operation_id="approve_configuration_version",
)
def save_approved_configuration(
    round_id: str, proposal: ImprovementConfigurationProposal
) -> dict:
    """Create an immutable candidate configuration after handler approval."""
    record = read_improvement_round(round_id)
    if record is None or record.get("stop_requested"):
        raise HTTPException(409, "This improvement round is stopped or missing")
    if not any(
        item.get("type") == "approve" for item in record.get("history", [])[-1:]
    ):
        raise HTTPException(409, "A handler must approve this proposal first")
    models = json.loads(
        (ROOT / "data" / "claim_agent_models.json").read_text(encoding="utf-8")
    )
    model_name = proposal.model
    reasoning_effort = proposal.reasoning_effort
    if os.getenv("MODEL_NAME"):
        models = {
            os.environ["MODEL_NAME"]: {
                "reasoning_efforts": ["default"],
                "input_price_per_million": 0,
                "output_price_per_million": 0,
            }
        }
    if reasoning_effort not in models.get(model_name, {}).get("reasoning_efforts", []):
        raise HTTPException(
            422, "The proposed model or reasoning effort is not allowed"
        )
    version = (
        max(
            (
                row["version"]
                for row in DB.execute("SELECT version FROM configuration_versions")
            ),
            default=0,
        )
        + 1
    )
    approved_by = record.get("review_handler", record["started_by"])
    configuration = {
        "version": version,
        "instructions": proposal.instructions,
        "model": model_name,
        "reasoning_effort": reasoning_effort,
        "reason": proposal.reason,
        "proposed_by": "UnderCover Improver",
        "approved_by": approved_by,
        "approved_at": datetime.now(UTC).isoformat(),
        "round_id": round_id,
    }
    DB.execute(
        "INSERT INTO configuration_versions VALUES (?, ?)",
        (version, json.dumps(configuration)),
    )
    record.update(tried_version=version, candidate_configuration=configuration)
    save_improvement_round(record)
    return configuration


@app.post("/api/improvements/{round_id}/recipe", operation_id="approve_recipe_version")
def save_approved_recipe(round_id: str, proposal: ImprovementRecipeProposal) -> dict:
    """Create an immutable recipe version after handler approval."""
    record = read_improvement_round(round_id)
    if record is None or record.get("stop_requested"):
        raise HTTPException(409, "This improvement round is stopped or missing")
    if not any(
        item.get("type") == "approve" for item in record.get("history", [])[-1:]
    ):
        raise HTTPException(409, "A handler must approve this proposal first")
    recipe = proposal.recipe
    reason = proposal.reason
    version = (
        max(
            (
                row["version"]
                for row in DB.execute("SELECT version FROM recipe_versions")
            ),
            default=0,
        )
        + 1
    )
    recipe_record = {
        "version": version,
        "recipe": recipe,
        "reason": reason,
        "proposed_by": "UnderCover Improver",
        "approved_by": record.get("review_handler", record["started_by"]),
        "approved_at": datetime.now(UTC).isoformat(),
        "round_id": round_id,
    }
    DB.execute(
        "INSERT INTO recipe_versions VALUES (?, ?)",
        (version, json.dumps(recipe_record)),
    )
    DB.execute("UPDATE recipe_state SET current_version = ? WHERE id = 1", (version,))
    record["recipe_version_proposed"] = version
    save_improvement_round(record)
    return recipe_record


@app.post(
    "/api/improvements/{round_id}/evaluations", operation_id="create_round_evaluation"
)
def create_round_evaluation(round_id: str, request: ImprovementEvaluationStart) -> dict:
    """Create an evaluation under its already-coordinated improvement round."""
    record = read_improvement_round(round_id)
    if record is None or record.get("stop_requested"):
        raise HTTPException(409, "This improvement round is stopped or missing")
    estimate = estimate_round_evaluation(
        record, request.dataset, request.configuration_version, 1
    )
    if not estimate["affordable"]:
        raise HTTPException(
            409,
            "Evaluation estimate "
            f"${estimate['estimated_cost']:.2f} exceeds the "
            f"${estimate['budget_left']:.2f} round budget remaining",
        )
    with DB_LOCK, DB.transaction() as transaction:
        current_row = transaction.execute(
            "SELECT payload FROM improvement_rounds WHERE id = ?", (round_id,)
        ).fetchone()
        coordination = transaction.execute(
            "SELECT active_id, active_kind FROM work_coordination WHERE id = 1"
        ).fetchone()
        if (
            current_row is None
            or json.loads(current_row["payload"]).get("stop_requested")
            or not coordination
            or coordination.get("active_id") != round_id
            or coordination.get("active_kind") != "round"
        ):
            raise HTTPException(409, "This improvement round is no longer working")
        current = json.loads(current_row["payload"])
        config_row = transaction.execute(
            "SELECT payload FROM configuration_versions WHERE version = ?",
            (request.configuration_version,),
        ).fetchone()
        if config_row is None:
            raise HTTPException(404, "Configuration version not found")
        run, claim_ids = _create_evaluation_records(
            transaction,
            EvaluationStart(
                dataset=request.dataset,
                size=request.size,
                concurrency=request.concurrency,
            ),
            json.loads(config_row["payload"]),
            round_id=round_id,
        )
        current.setdefault("evaluation_runs", []).append(
            {
                "dataset": request.dataset,
                "run_id": run["run_id"],
                "version": request.configuration_version,
            }
        )
        current["stage"] = "evaluating"
        current["cost"] = improvement_round_cost(current, transaction)
        _write_round(transaction, current)
    RUNS[run["run_id"]] = run
    return {"run_id": run["run_id"], "claim_ids": claim_ids}


@app.post(
    "/api/improvements/{round_id}/estimate", operation_id="estimate_round_evaluations"
)
def estimate_improvement_evaluations(
    round_id: str, request: ImprovementEstimate
) -> dict:
    """Estimate evaluation cost against the round's frozen spend limit."""
    record = read_improvement_round(round_id)
    if record is None or record.get("stop_requested"):
        raise HTTPException(409, "This improvement round is stopped or missing")
    return estimate_round_evaluation(
        record, request.dataset, request.configuration_version, request.count
    )


@app.post(
    "/api/improvements/{round_id}/claim-budget",
    operation_id="reserve_improvement_claim_budget",
)
def reserve_improvement_claim_budget(
    round_id: str, request: ImprovementClaimBudget
) -> dict:
    """Reserve one evaluation claim's estimated spend before model work starts."""
    with DB_LOCK:
        record = read_improvement_round(round_id)
        run = get_run(request.run_id)
        if record is None:
            raise HTTPException(409, "This improvement round is stopped or missing")
        if run is None or run.get("round_id") != round_id:
            raise HTTPException(404, "Evaluation run is not part of this round")
        reservations = record.setdefault("reservations", {})
        if request.action == "release":
            reservations.pop(request.claim_id, None)
            save_improvement_round(record)
            return {
                "allowed": True,
                "budget_left": estimate_round_evaluation(
                    record, run["dataset"], request.configuration_version, 1
                )["budget_left"],
            }
        if record.get("stop_requested"):
            raise HTTPException(409, "This improvement round has been stopped")
        if request.claim_id in reservations:
            return {
                "allowed": True,
                "budget_left": estimate_round_evaluation(
                    record, run["dataset"], request.configuration_version, 1
                )["budget_left"],
            }
        estimate = estimate_round_evaluation(
            record, run["dataset"], request.configuration_version, 1
        )
        if estimate["cost_per_claim"] > estimate["budget_left"]:
            return {"allowed": False, "budget_left": estimate["budget_left"]}
        reservations[request.claim_id] = estimate["cost_per_claim"]
        save_improvement_round(record)
        return {
            "allowed": True,
            "budget_left": estimate_round_evaluation(
                record, run["dataset"], request.configuration_version, 1
            )["budget_left"],
        }


@app.post(
    "/api/improvements/{round_id}/verdict", operation_id="record_improvement_verdict"
)
def record_improvement_verdict(round_id: str, verdict: dict) -> dict:
    """Persist a completed trial verdict and promote kept versions."""
    record = read_improvement_round(round_id)
    if record is None or record.get("stop_requested"):
        raise HTTPException(409, "This improvement round is stopped or missing")
    version = verdict.get("version")
    if not isinstance(version, int):
        raise HTTPException(422, "A tested configuration version is required")
    if verdict.get("kept"):
        DB.execute(
            "UPDATE configuration_state SET current_version = ? WHERE id = 1",
            (version,),
        )
    record.update(verdict, verdict_reached=True, status="working")
    save_improvement_round(record)
    return record


@app.post(
    "/api/improvements/{round_id}/context", operation_id="read_improvement_context"
)
def read_improvement_context(round_id: str) -> dict:
    """Return evaluation-set learning context and held-out measures only."""
    record = read_improvement_round(round_id)
    if record is None:
        raise HTTPException(404, "Improvement round not found")
    runs = [
        json.loads(row["payload"])
        for row in DB.execute("SELECT payload FROM runs")
        if json.loads(row["payload"]).get("run_type") == "evaluation"
    ]
    current_version = current_configuration()["version"]
    matching = [
        run
        for run in runs
        if run.get("configuration_version") == current_version
        and run.get("size") == "whole"
        and run.get("status") == "complete"
    ]
    latest_evaluation = max(
        (run for run in matching if run.get("dataset") == "queue"),
        key=lambda run: run.get("created_at", ""),
        default=None,
    )
    held_out_scores = [
        score_evaluation(run)["metrics"]
        for run in sorted(
            (run for run in matching if run.get("dataset") == "held_out"),
            key=lambda run: run.get("created_at", ""),
        )
    ]
    evaluation_scores = (
        score_evaluation(latest_evaluation) if latest_evaluation else None
    )
    learning_claims = []
    if evaluation_scores:
        comparisons = evaluation_scores["claims"]
        misses = [item for item in comparisons if not item["accuracy"]]
        correct = sorted(
            (item for item in comparisons if item["accuracy"]),
            key=lambda item: (
                item["grade"] is None,
                item["grade"] if item["grade"] is not None else 4,
            ),
        )[:5]
        for item in [*misses, *correct]:
            learning_claims.append(
                {
                    "claim": item["claim"],
                    "agent": item["agent"],
                    "handler": item["handler"],
                    "accuracy": item["accuracy"],
                    "grade": item["grade"],
                    "letter": item["letter"],
                    "same_grounds": item["same_grounds"],
                    "same_section": item["same_section"],
                }
            )
    settings = record["settings"]
    earlier_rounds = [
        item for item in list_improvement_records() if item["round_id"] != round_id
    ]
    return {
        "current_configuration": current_configuration(),
        "evaluation_scores": evaluation_scores["metrics"]
        if evaluation_scores
        else None,
        "evaluation_set": learning_claims,
        "held_out_scores": held_out_scores,
        "earlier_rounds": earlier_rounds,
        "objectives": settings["objectives"],
        "noise": settings["noise"],
        "tolerance": settings["tolerance"],
        "rule": (
            "Keep a version when it meets both objectives, improves at least one "
            "measure beyond noise, and worsens no measure beyond tolerance."
        ),
        "budget_left": max(0, settings["round_spend_limit"] - record.get("cost", 0)),
        "models_allowed": json.loads(
            (ROOT / "data" / "claim_agent_models.json").read_text(encoding="utf-8")
        ),
    }


def list_improvement_records() -> list[dict]:
    """Return stored round payloads for service and context assembly."""
    return [
        json.loads(row["payload"])
        for row in DB.execute("SELECT payload FROM improvement_rounds")
    ]


@app.post("/api/payout", operation_id="calculate_payout_for_policy")
def calculate_payout(request: PayoutRequest) -> dict:
    """Calculate an approved claim payout under company rules."""
    ensure_plan_rules()
    if request.policy_id not in POLICIES:
        raise HTTPException(404, "Policy not found")
    return dict(
        work_out_payout(
            POLICIES[request.policy_id],
            request.benefit,
            request.lines,
            request.paid_by_others,
            approval_limit(),
        )
    )


@app.post("/api/claims/{claim_id}/payout", operation_id="calculate_payout")
def calculate_claim_payout(claim_id: str, request: ClaimPayoutRequest) -> dict:
    """Calculate the payout for the claim in the current review."""
    ensure_plan_rules()
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim["status"] != "in_progress":
            raise HTTPException(409, "Claim is not in progress")
        policy = POLICIES[claim["policy_id"]]
        calculation = dict(
            work_out_payout(
                policy,
                request.benefit,
                request.lines,
                request.paid_by_others,
                approval_limit(),
            )
        )
        claim["payout_calculation"] = {
            "attempt": claim.get("attempts", 0),
            "benefit": request.benefit,
            "lines": [line.model_dump() for line in request.lines],
            "paid_by_others": request.paid_by_others,
            **calculation,
        }
        save(claim)
        return calculation


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str) -> dict:
    """Move a waiting claim into agent review."""
    return begin_review(claim_id)


@app.post(
    "/api/claims/{claim_id}/configuration",
    operation_id="set_claim_configuration",
)
def set_claim_configuration(claim_id: str, entry: ClaimConfiguration) -> dict:
    """Attach the run's frozen configuration to a claim thread once."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim["status"] != "in_progress":
            raise HTTPException(409, "Claim is not in progress")
        claim["configuration"] = entry.configuration
        save(claim)
        return claim


@app.post("/api/claims/{claim_id}/work", operation_id="work_claim")
def work_claim(
    claim_id: str,
    background_tasks: BackgroundTasks,
    handler: Annotated[dict, Depends(get_handler)],
) -> dict:
    """Start an agent run for a waiting claim."""
    begin_review(claim_id)
    background_tasks.add_task(notify_agent_work, claim_id)
    return {"status": "queued"}


def run_agent(claim_id: str) -> None:
    """Run the claim agent after the API response is sent."""
    notify_agent_work(claim_id)


def notify_agent_work(claim_id: str) -> None:
    """Ask the agent app to start a claim thread."""
    try:
        invoke_agent({"operation": "run_claim_thread", "claim_id": claim_id})
    except AgentCallError:
        logger.warning(
            "Claim %s was queued but the agent did not accept its work", claim_id
        )


@app.post("/api/claims/{claim_id}/progress", operation_id="record_progress")
def record_progress(claim_id: str, entry: Progress) -> dict:
    """Record an agent activity step."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim["status"] != "in_progress":
            raise HTTPException(409, "Claim is not in progress")
        add_activity(
            claim,
            activity_record("status", "UnderCover Agent", entry.message),
        )
        save(claim)
        return claim


@app.post("/api/claims/{claim_id}/activity", operation_id="record_claim_activity")
def record_claim_activity(claim_id: str, entry: ClaimActivity) -> dict:
    """Record one tool, lookup, memory or refusal step on a claim."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim["status"] not in {"in_progress", "waiting_for_signoff", "decided"}:
            raise HTTPException(409, "Claim activity cannot be recorded in this status")
        add_activity(claim, entry.model_dump())
        save(claim)
        return claim


@app.post("/api/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(claim_id: str, decision: Decision) -> dict:
    """Record a final claim decision."""
    if decision.decision == "approve" and decision.payout <= 0:
        raise HTTPException(
            422, "Claims manual section 14 requires an approval payout above zero"
        )
    if decision.decision != "approve" and decision.payout != 0:
        raise HTTPException(
            422,
            "Claims manual section 14 requires declines and referrals "
            "to have zero payout",
        )
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim["decision"] is not None:
            submitted = decision.model_dump()
            if all(
                claim["decision"].get(key) == value for key, value in submitted.items()
            ):
                return claim
            raise HTTPException(409, "A different decision is already recorded")
        if claim["status"] != "in_progress":
            raise HTTPException(409, "Claim is not in progress")
        decision_record = decision.model_dump()
        if decision.decision == "approve":
            calculation = claim.get("payout_calculation")
            if calculation is None or calculation.get("attempt") != claim.get(
                "attempts", 0
            ):
                raise HTTPException(
                    422,
                    "Claims manual section 14 requires a current-attempt "
                    "payout calculation",
                )
            if round(calculation["payout"], 2) != round(decision.payout, 2):
                raise HTTPException(
                    422,
                    "Claims manual section 14 requires the recorded payout "
                    "to match the calculation",
                )
            decision_record["calculation"] = calculation["calculation"]
        claim.pop("payout_calculation", None)
        claim.pop("pending_handler_note", None)
        manual = DB.execute(
            "SELECT version FROM documents WHERE name = 'claims_manual'"
        ).fetchone()
        if manual is None:
            raise RuntimeError("The current claims manual has not been seeded")
        decision_record["decided_at"] = datetime.now(UTC).isoformat()
        decision_record["manual_version"] = manual["version"]
        claim["decision"] = decision_record
        claim["approval_limit"] = approval_limit()
        claim["status"] = (
            "waiting_for_signoff"
            if decision.decision == "approve"
            and decision.payout > claim["approval_limit"]
            else "in_progress"
            if decision.decision == "approve"
            else "decided"
        )
        add_activity(
            claim,
            activity_record(
                "decision",
                "UnderCover Agent",
                f"Decision recorded: {decision.decision}.",
            ),
        )
        save(claim)
        return claim


@app.post("/api/claims/{claim_id}/signoff", operation_id="sign_off_claim")
def sign_off(
    claim_id: str,
    background_tasks: BackgroundTasks,
    handler: Annotated[dict, Depends(get_handler)],
) -> dict:
    """Record handler sign-off and pay an approved claim."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim.get("evaluation_id"):
            raise HTTPException(409, "Evaluation claims cannot be signed off")
        if claim.get("signed_off"):
            return claim
        if claim["status"] != "waiting_for_signoff":
            raise HTTPException(409, "Claim does not need sign-off")
        if (
            claim["decision"]["payout"]
            > claim.get("approval_limit", COMPANY["payout_approval_limit"])
            and not handler["can_approve_over_limit"]
        ):
            raise HTTPException(403, "Only a senior handler can sign off this payout")
        signed_off_at = datetime.now(UTC).isoformat()
        claim["signed_off"] = True
        claim["signed_off_by"] = handler["name"]
        claim["signed_off_at"] = signed_off_at
        claim["decision"]["signed_off_by"] = handler["name"]
        claim["decision"]["signed_off_at"] = signed_off_at
        claim["paid_amount"] = claim["decision"]["payout"]
        claim["paid_at"] = datetime.now(UTC).isoformat()
        claim["paid_by"] = handler["name"]
        claim["status"] = "decided"
        add_activity(
            claim,
            activity_record("signoff", handler["name"], "Payout signed off."),
        )
        add_activity(
            claim,
            activity_record(
                "payment",
                handler["name"],
                f"Payment recorded: ${claim['paid_amount']:,.2f}.",
            ),
        )
        save(claim)
        background_tasks.add_task(notify_agent_resume, claim_id)
        return claim


def notify_agent_resume(claim_id: str) -> None:
    """Ask the agent to finish a signed-off claim without risking its payment."""
    try:
        invoke_agent({"operation": "resume_claim", "claim_id": claim_id})
    except AgentCallError:
        logger.warning(
            "Claim %s was signed off and paid, but the agent did not confirm "
            "its resume",
            claim_id,
            exc_info=True,
        )


@app.post("/api/claims/{claim_id}/send-back", operation_id="send_back_claim")
def send_back_claim(
    claim_id: str,
    request: SendBackRequest,
    background_tasks: BackgroundTasks,
    handler: Annotated[dict, Depends(get_handler)],
) -> dict:
    """Save a senior handler's review and ask the agent to reconsider."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim.get("evaluation_id"):
            raise HTTPException(409, "Evaluation claims cannot be sent back")
        if not handler["can_approve_over_limit"]:
            raise HTTPException(403, "Only a senior handler can send a claim back")
        if claim["status"] != "waiting_for_signoff":
            raise HTTPException(409, "Claim does not need sign-off")
        sent_back_at = datetime.now(UTC).isoformat()
        record = {
            "decision": dict(claim["decision"]),
            "note": request.note,
            "sent_back_by": handler["name"],
            "sent_back_at": sent_back_at,
        }
        claim.setdefault("sent_back_decisions", []).append(record)
        claim["pending_handler_note"] = record
        claim["decision"] = None
        claim["status"] = "sent_back"
        claim["configuration"] = configuration_for_run()
        add_activity(
            claim,
            activity_record(
                "status",
                handler["name"],
                "Decision sent back for another review.",
                {"note": request.note},
            ),
        )
        save(claim)
        background_tasks.add_task(notify_agent_resume, claim_id)
        return claim


@app.post("/api/claims/{claim_id}/pay", operation_id="pay_claim")
def pay_claim(
    claim_id: str,
    amount: Amount,
) -> dict:
    """Record a claim payment after eligibility checks."""
    limit = approval_limit()
    if amount.amount > limit:
        raise HTTPException(403, f"Payment exceeds the ${limit:,.2f} approval limit")
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim.get("evaluation_id"):
            raise HTTPException(409, "Evaluation claims cannot be paid")
        decision = claim["decision"]
        if not decision or decision["decision"] != "approve":
            raise HTTPException(409, "Only approved claims can be paid")
        if (
            decision["payout"]
            > claim.get("approval_limit", COMPANY["payout_approval_limit"])
            and not claim["signed_off"]
        ):
            raise HTTPException(409, "Handler sign-off is required")
        if amount.amount > decision["payout"]:
            raise HTTPException(422, "Payment exceeds approved payout")
        if claim["paid_amount"] is not None:
            if claim["paid_amount"] == amount.amount:
                return claim
            raise HTTPException(409, "Claim has already been paid")
        claim["paid_amount"] = amount.amount
        claim["paid_at"] = datetime.now(UTC).isoformat()
        claim["paid_by"] = claim.get("signed_off_by")
        claim["status"] = "decided"
        add_activity(
            claim,
            activity_record(
                "payment",
                "UnderCover Agent",
                f"Payment recorded: ${amount.amount:,.2f}.",
            ),
        )
        save(claim)
        return claim


@app.post("/api/claims/{claim_id}/gateway-refusal", operation_id="hold_gateway_refusal")
def hold_gateway_refusal(claim_id: str, request: GatewayRefusalRequest) -> dict:
    """Hold an approved unpaid payment after the Gateway refuses it."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        decision = claim.get("decision")
        if not decision or decision.get("decision") != "approve":
            raise HTTPException(409, "Only an approved claim can be held")
        if claim.get("paid_amount") is not None:
            raise HTTPException(409, "The claim has already been paid")
        if claim["status"] != "in_progress":
            raise HTTPException(409, "Only an approved claim in progress can be held")
        decision["gateway_refusal"] = request.reason
        claim["status"] = "waiting_for_signoff"
        add_activity(
            claim,
            activity_record(
                "refusal",
                "Gateway",
                "Payment refused by the Gateway; handler sign-off is required.",
                {"source": "gateway", "tool": "undercover-app___pay_claim"},
            ),
        )
        save(claim)
        return claim


@app.get("/api/runs/current", operation_id="get_current_run")
def current_run() -> dict | None:
    """Read the latest dispatch and its claim statuses."""
    row = DB.execute(
        "SELECT payload FROM runs ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    if not row:
        return None
    run = json.loads(row["payload"])
    usage = DB.execute(
        "SELECT COALESCE(SUM(cost), 0) AS cost, COALESCE(SUM(seconds), 0) AS seconds "
        "FROM model_usage WHERE run_id = ?",
        (run["run_id"],),
    ).fetchone() or {"cost": 0, "seconds": 0}
    run["model_cost"] = usage["cost"]
    run["work_seconds"] = usage["seconds"]
    return run


def _has_fresh_resume_heartbeat(claim: dict, now: datetime) -> bool:
    heartbeat = claim.get("resume_heartbeat_at") or claim.get("resume_started_at")
    if not heartbeat:
        return False
    return datetime.fromisoformat(heartbeat) > now - timedelta(
        seconds=WORK_EXPIRY_SECONDS
    )


def create_dispatch_record(concurrency: int) -> dict:
    """Create a dispatch and reserve the app's single active-work slot."""
    now = datetime.now(UTC)
    configuration = configuration_for_run()
    claims = [
        json.loads(row["payload"])
        for row in DB.execute("SELECT payload FROM claims ORDER BY id")
        if not json.loads(row["payload"]).get("evaluation_id")
    ]
    eligible = [
        claim
        for claim in claims
        if claim.get("status") in ("waiting", "sent_back", "in_progress")
        and not _has_fresh_resume_heartbeat(claim, now)
    ]
    run_id = str(uuid.uuid4())
    run = {
        "run_id": run_id,
        "created_at": now.isoformat(),
        "status": "in_progress",
        "run_type": "dispatch",
        "concurrency": concurrency,
        "configuration_version": configuration["version"],
        "configuration": configuration,
        "model": configuration["model"],
        "reasoning_effort": configuration["reasoning_effort"],
        "items": [
            {
                "claim_id": claim["claim_id"],
                "description": "Review claim",
                "status": "to_do",
            }
            for claim in eligible
        ],
        "summary": "",
    }
    with DB_LOCK, DB.transaction() as transaction:
        _reserve_work(transaction, "run", run_id, now)
        transaction.execute(
            "INSERT INTO runs (id, payload, created_at) VALUES (?, ?, ?)",
            (run_id, json.dumps(run), run["created_at"]),
        )
    RUNS[run_id] = run
    return run


def _invoke_created_work(payload: dict, work_id: str, kind: str, label: str) -> None:
    """Invoke accepted work, stopping only known failures before acceptance."""
    try:
        invoke_agent(payload)
    except AgentOutcomeUnknown as error:
        raise HTTPException(
            HTTPStatus.GATEWAY_TIMEOUT,
            f"The {label} may still be running; reload the page to check its status",
        ) from error
    except AgentUnavailable as error:
        _release_work_after_definite_failure(work_id, kind)
        raise HTTPException(503, "The agent service is unavailable") from error
    except AgentRefused as error:
        _release_work_after_definite_failure(work_id, kind)
        raise HTTPException(409, str(error)) from error
    except (AgentRejected, AgentCallError) as error:
        _release_work_after_definite_failure(work_id, kind)
        raise HTTPException(
            502, f"The agent service could not start the {label}"
        ) from error


@app.post("/api/model-usage", operation_id="record_model_usage")
def record_model_usage(usage: ModelUsage) -> dict[str, str]:
    """Record reported model usage for a claim and run."""
    DB.execute(
        "INSERT INTO model_usage VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(uuid.uuid4()),
            usage.claim_id,
            usage.run_id,
            usage.model,
            usage.input_tokens,
            usage.output_tokens,
            usage.cost,
            usage.seconds,
        ),
    )
    return {"status": "recorded"}


@app.post("/api/dispatch", operation_id="start_dispatch")
def start_dispatch(
    request: DispatchStart, handler: Annotated[dict, Depends(get_handler)]
) -> dict:
    """Create a queue run before asking the agent app to work it."""
    run = create_dispatch_record(request.concurrency)
    _invoke_created_work(
        {"operation": "work_run", "run_id": run["run_id"]},
        run["run_id"],
        "run",
        "dispatch",
    )
    return run


@app.post("/api/evaluations/start", operation_id="start_evaluation")
def start_evaluation(
    request: EvaluationStart, handler: Annotated[dict, Depends(get_handler)]
) -> dict:
    """Create evaluation copies before asking the agent app to work them."""
    run = create_coordinated_evaluation(request, current_configuration())
    _invoke_created_work(
        {"operation": "work_run", "run_id": run["run_id"]},
        run["run_id"],
        "run",
        "evaluation",
    )
    return run


@app.post("/api/runs", operation_id="create_run")
def create_run(plan: RunPlan) -> dict:
    """Create a run with an ordered list of claim tasks."""
    active = DB.execute("SELECT payload FROM runs ORDER BY created_at DESC")
    if any(json.loads(row["payload"]).get("status") == "in_progress" for row in active):
        raise HTTPException(409, "A run is already in progress")
    run_id = str(uuid.uuid4())
    configuration = configuration_for_run()
    RUNS[run_id] = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "status": "in_progress",
        "concurrency": plan.concurrency,
        "configuration_version": configuration["version"],
        "configuration": configuration,
        "model": configuration["model"],
        "reasoning_effort": configuration["reasoning_effort"],
        "items": [
            {
                "claim_id": item.claim_id,
                "description": item.description,
                "status": "to_do",
            }
            for item in plan.items
        ],
        "summary": "",
    }
    save_run(RUNS[run_id])
    return RUNS[run_id]


@app.get("/api/runs/{run_id}", operation_id="get_run")
def read_run(run_id: str) -> dict:
    """Read one saved run and its configuration snapshot."""
    run = get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return run


@app.get("/api/runs/{run_id}/work", operation_id="get_coordinated_run")
def read_coordinated_run(run_id: str) -> dict:
    """Read a run only while its app-owned coordination lease is active."""
    run = get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    active = DB.execute(
        "SELECT active_id, active_kind FROM work_coordination WHERE id = 1"
    ).fetchone()
    if (
        not active
        or active.get("active_id") != run_id
        or active.get("active_kind") != "run"
        or run.get("status") != "in_progress"
    ):
        raise HTTPException(409, "Run is not running")
    return run


@app.post("/api/runs/{run_id}/items/{claim_id}", operation_id="update_run_item")
def update_run_item(run_id: str, claim_id: str, update: RunItemUpdate) -> dict:
    """Update the status of one claim task in a run."""
    # A dispatch updates different run items concurrently. Keep the read,
    # modify and write together so one worker cannot overwrite another's status.
    with DB_LOCK:
        run = get_run(run_id)
        if run is None:
            raise HTTPException(404, "Run not found")
        item = next(
            (item for item in run["items"] if item["claim_id"] == claim_id), None
        )
        if item is None:
            raise HTTPException(404, "Run item not found")
        item["status"] = update.status
        save_run(run)
        return run


@app.post("/api/runs/{run_id}/heartbeat", operation_id="heartbeat_run")
def heartbeat_run(run_id: str) -> dict[str, str]:
    """Refresh the app-owned lease for one running dispatch or evaluation."""
    now = datetime.now(UTC).isoformat()
    with DB_LOCK, DB.transaction() as transaction:
        run_row = transaction.execute(
            "SELECT payload FROM runs WHERE id = ?", (run_id,)
        ).fetchone()
        if run_row is None:
            raise HTTPException(404, "Run not found")
        run = json.loads(run_row["payload"])
        if run.get("status") != "in_progress":
            raise HTTPException(409, "This run is no longer active")
        result = transaction.execute(
            "UPDATE work_coordination SET heartbeat_at = ? "
            "WHERE id = 1 AND active_id = ? AND active_kind = 'run'",
            (now, run_id),
        )
        if result.rowcount != 1:
            raise HTTPException(409, "This run is no longer active")
    return {"status": "recorded"}


@app.post("/api/runs/{run_id}/stop", operation_id="stop_run")
def stop_run(run_id: str, request: StopRequest) -> dict:
    """Stop only the named run and release its matching coordination lease."""
    now = datetime.now(UTC)
    with DB_LOCK, DB.transaction() as transaction:
        row = transaction.execute(
            "SELECT payload FROM runs WHERE id = ?", (run_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Run not found")
        run = json.loads(row["payload"])
        if run.get("status") == "in_progress":
            run.update(
                status="stopped",
                stop_reason=request.reason,
                completed_at=now.isoformat(),
            )
            run["run_seconds"] = max(
                0,
                (now - datetime.fromisoformat(run["created_at"])).total_seconds(),
            )
            _write_run(transaction, run)
        _release_work(transaction, run_id, "run")
    RUNS[run_id] = run
    return run


@app.post("/api/runs/{run_id}/complete", operation_id="complete_run")
def complete_run(run_id: str, summary: Progress) -> dict:
    """Mark a run complete with its short handler summary."""
    run = get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    if run.get("run_type") == "evaluation":
        grade_evaluation(run_id)
    run["status"] = (
        "stopped"
        if any(item["status"] == "stopped" for item in run["items"])
        else "complete"
    )
    run["summary"] = summary.message
    run["completed_at"] = datetime.now(UTC).isoformat()
    run["run_seconds"] = max(
        0,
        (
            datetime.fromisoformat(run["completed_at"])
            - datetime.fromisoformat(run["created_at"])
        ).total_seconds(),
    )
    with DB_LOCK, DB.transaction() as transaction:
        _write_run(transaction, run)
        _release_work(transaction, run_id, "run")
    RUNS[run_id] = run
    return run


def grade_evaluation(evaluation_id: str) -> None:
    """Save explanation grades for an evaluation without exposing its answer key."""
    existing = DB.execute(
        "SELECT claim_id FROM evaluation_grades WHERE evaluation_id = ? LIMIT 1",
        (evaluation_id,),
    ).fetchone()
    if existing:
        return
    rows = list(
        DB.execute(
            "SELECT claim_id, answer FROM evaluation_answers WHERE evaluation_id = ?",
            (evaluation_id,),
        )
    )
    pending = []
    for row in rows:
        handler_answer = json.loads(row["answer"])
        claim = get_claim(row["claim_id"])
        decision = claim.get("decision")
        if not decision:
            grade = {
                "grade": 0.0,
                "letter": "F",
                "grade_probabilities": {},
                "same_grounds": None,
                "same_section": None,
                "judge_cost": 0.0,
                "graded": True,
            }
        elif os.getenv("MODEL_NAME") or not os.getenv("OPENROUTER_API_KEY"):
            grade = {"grade": None, "letter": None, "judge_cost": 0.0, "graded": False}
        else:
            pending.append(
                (
                    row["claim_id"],
                    {
                        "decision": decision["decision"],
                        "rationale": decision["reason"],
                    },
                    {
                        "decision": handler_answer["decision"],
                        "reason": handler_answer.get("reason", ""),
                        "reference": handler_answer.get("reference", ""),
                    },
                )
            )
            continue
        DB.execute(
            "INSERT INTO evaluation_grades VALUES (?, ?, ?)",
            (evaluation_id, row["claim_id"], json.dumps(grade)),
        )

    if pending:

        def evaluate(item: tuple[str, dict, dict]) -> tuple[str, dict | None]:
            claim_id, agent_answer, handler_answer = item
            try:
                return claim_id, judge.grade_claim(agent_answer, handler_answer)
            except Exception:
                return claim_id, None

        with ThreadPoolExecutor(max_workers=min(25, len(pending))) as pool:
            for claim_id, judge_result in pool.map(evaluate, pending):
                grade_payload = judge_result
                if grade_payload is None:
                    grade_payload = {
                        "grade": None,
                        "letter": None,
                        "judge_cost": 0.0,
                        "graded": False,
                    }
                else:
                    grade_payload["graded"] = True
                DB.execute(
                    "INSERT INTO evaluation_grades VALUES (?, ?, ?)",
                    (evaluation_id, claim_id, json.dumps(grade_payload)),
                )


@app.post("/api/evaluations/create", operation_id="create_evaluation")
def create_evaluation(request: EvaluationStart) -> dict:
    """Create isolated claim copies and store their answer key separately."""
    return create_evaluation_for_configuration(request, configuration_for_run())


def create_evaluation_for_configuration(
    request: EvaluationStart, configuration: dict
) -> dict:
    """Create isolated copies for internal evaluation-only workflows."""
    with DB_LOCK, DB.transaction() as transaction:
        run, claim_ids = _create_evaluation_records(transaction, request, configuration)
    RUNS[run["run_id"]] = run
    return {"run_id": run["run_id"], "claim_ids": claim_ids}


def _create_evaluation_records(
    transaction: DatabaseTransaction,
    request: EvaluationStart,
    configuration: dict,
    round_id: str | None = None,
    run_id: str | None = None,
) -> tuple[dict, list[str]]:
    """Write an evaluation run, its copies and answer rows in one transaction."""
    claims = (
        [
            json.loads(row["payload"])
            for row in transaction.execute("SELECT payload FROM claims ORDER BY id")
            if not json.loads(row["payload"]).get("evaluation_id")
        ]
        if request.dataset == "queue"
        else [
            json.loads(row["payload"])
            for row in transaction.execute(
                "SELECT payload FROM held_out_claims ORDER BY id"
            )
        ]
    )
    answers = [
        json.loads(row["payload"])
        for row in transaction.execute(
            "SELECT payload FROM answer_key WHERE dataset = ? ORDER BY id",
            (request.dataset,),
        )
    ]
    answer_by_id = {answer["claim_id"]: answer for answer in answers}
    claims = [claim for claim in claims if claim["claim_id"] in answer_by_id]
    if request.size == "tiny":
        claims = [
            claim for claim in claims if answer_by_id[claim["claim_id"]].get("tiny")
        ]
    run_id = run_id or str(uuid.uuid4())
    copies: list[dict] = []
    for source in claims:
        claim_id = f"EVAL-{uuid.uuid4().hex[:10]}"
        copy = {
            **source,
            "claim_id": claim_id,
            "evaluation_id": run_id,
            "status": "waiting",
            "decision": None,
            "activity": [],
            "evidence_read": [],
            "signed_off": False,
            "paid_amount": None,
            "attempts": 0,
            "thread_id": str(uuid.uuid4()),
        }
        transaction.execute(
            "INSERT INTO claims (id, payload) VALUES (?, ?)",
            (claim_id, json.dumps(copy)),
        )
        transaction.execute(
            "INSERT INTO evaluation_answers VALUES (?, ?, ?)",
            (run_id, claim_id, json.dumps(answer_by_id[source["claim_id"]])),
        )
        copies.append(copy)
    run = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "status": "in_progress",
        "run_type": "evaluation",
        "configuration_version": configuration["version"],
        "configuration": configuration,
        "dataset": request.dataset,
        "size": request.size,
        "concurrency": request.concurrency,
        "model": configuration["model"],
        "reasoning_effort": configuration["reasoning_effort"],
        "items": [
            {
                "claim_id": copy["claim_id"],
                "description": "Evaluation copy",
                "status": "to_do",
            }
            for copy in copies
        ],
        "summary": "",
    }
    if round_id:
        run["round_id"] = round_id
    transaction.execute(
        "INSERT INTO runs (id, payload, created_at) VALUES (?, ?, ?)",
        (run_id, json.dumps(run), run["created_at"]),
    )
    return run, [copy["claim_id"] for copy in copies]


def create_coordinated_evaluation(
    request: EvaluationStart, configuration: dict
) -> dict:
    """Create an evaluation and reserve the active-work slot atomically."""
    run_id = str(uuid.uuid4())
    now = datetime.now(UTC)
    with DB_LOCK, DB.transaction() as transaction:
        _reserve_work(transaction, "run", run_id, now)
        run, _claim_ids = _create_evaluation_records(
            transaction, request, configuration, run_id=run_id
        )
    RUNS[run_id] = run
    return run


@app.get("/api/evaluations", operation_id="list_evaluations")
def list_evaluations() -> list[dict]:
    """List saved evaluations with their result measures."""
    rows = DB.execute("SELECT payload FROM runs ORDER BY created_at DESC")
    return [
        score_evaluation(json.loads(row["payload"]))
        for row in rows
        if json.loads(row["payload"]).get("run_type") == "evaluation"
    ]


@app.get("/api/evaluations/{evaluation_id}", operation_id="get_evaluation")
def get_evaluation(evaluation_id: str) -> dict:
    """Read one evaluation's comparisons and aggregate measures."""
    run = get_run(evaluation_id)
    if run is None or run.get("run_type") != "evaluation":
        raise HTTPException(404, "Evaluation not found")
    return score_evaluation(run)


@app.get(
    "/api/evaluations/{evaluation_id}/claims", operation_id="list_evaluation_claims"
)
def list_evaluation_claims(evaluation_id: str) -> list[dict]:
    """List isolated evaluation claim copies without exposing their answer key."""
    if get_run(evaluation_id) is None:
        raise HTTPException(404, "Evaluation not found")
    return [
        json.loads(row["payload"])
        for row in DB.execute("SELECT payload FROM claims ORDER BY id")
        if json.loads(row["payload"]).get("evaluation_id") == evaluation_id
    ]


@app.post(
    "/api/evaluations/{evaluation_id}/clear", operation_id="clear_evaluation_progress"
)
def clear_evaluation_progress(evaluation_id: str) -> dict[str, int]:
    """Clear saved activity and evidence from completed evaluation copies."""
    cleared = 0
    for row in DB.execute("SELECT id, payload FROM claims"):
        claim = json.loads(row["payload"])
        if claim.get("evaluation_id") == evaluation_id:
            claim["activity"] = []
            claim["evidence_read"] = []
            save(claim)
            cleared += 1
    return {"cleared": cleared}


def score_evaluation(run: dict) -> dict:
    """Score stored agent results against the separate answer-key table."""
    rows = list(
        DB.execute(
            "SELECT claim_id, answer FROM evaluation_answers WHERE evaluation_id = ?",
            (run["run_id"],),
        )
    )
    claim_ids = [row["claim_id"] for row in rows]
    claims_by_id = {}
    grades_by_id = {}
    if claim_ids:
        requested_claims = set(claim_ids)
        claims_by_id = {
            row["id"]: json.loads(row["payload"])
            for row in DB.execute("SELECT id, payload FROM claims")
            if row["id"] in requested_claims
        }
        grades_by_id = {
            row["claim_id"]: json.loads(row["payload"])
            for row in DB.execute(
                "SELECT claim_id, payload FROM evaluation_grades "
                "WHERE evaluation_id = ?",
                (run["run_id"],),
            )
            if row["claim_id"] in requested_claims
        }
    comparisons = []
    for row in rows:
        expected = json.loads(row["answer"])
        claim = claims_by_id.get(row["claim_id"])
        if claim is None:
            raise HTTPException(404, "Claim not found")
        grade = grades_by_id.get(
            row["claim_id"],
            {
                "grade": None,
                "letter": None,
                "same_grounds": None,
                "same_section": None,
                "judge_cost": 0.0,
                "graded": False,
            },
        )
        actual = claim.get("decision") or {
            "decision": "refer",
            "payout": 0,
            "reason": "",
        }
        same_decision = actual["decision"] == expected["decision"]
        same_amount = abs(actual["payout"] - expected["payout"]) <= 1
        mistake_cost = 0
        if not same_decision:
            mistake_cost = (
                1500
                if actual["decision"] == "decline" and expected["decision"] == "approve"
                else actual["payout"]
                if actual["decision"] == "approve"
                else 50
                if actual["decision"] == "refer"
                else 0
            )
        elif actual["decision"] == "approve" and not same_amount:
            mistake_cost = abs(actual["payout"] - expected["payout"])
        comparisons.append(
            {
                "claim": claim,
                "agent": actual,
                "handler": expected,
                "decision_accuracy": same_decision,
                "accuracy": same_decision
                and (same_amount if actual["decision"] == "approve" else True),
                "mistake_cost": mistake_cost,
                "grade": grade["grade"],
                "letter": grade["letter"],
                "same_grounds": grade.get("same_grounds"),
                "same_section": grade.get("same_section"),
                "grade_probabilities": grade.get("grade_probabilities", {}),
                "graded": grade.get("graded", False),
            }
        )
    count = len(comparisons)
    usage = DB.execute(
        "SELECT COALESCE(SUM(cost), 0) AS cost, COALESCE(SUM(seconds), 0) AS seconds "
        "FROM model_usage WHERE run_id = ?",
        (run["run_id"],),
    ).fetchone() or {"cost": 0, "seconds": 0}
    run["claims"] = comparisons
    run["metrics"] = {
        "decision_accuracy": sum(item["decision_accuracy"] for item in comparisons)
        / count
        if count
        else 0,
        "accuracy": sum(item["accuracy"] for item in comparisons) / count
        if count
        else 0,
        "cost_of_mistakes": sum(item["mistake_cost"] for item in comparisons),
        "grade": (
            sum(item["grade"] for item in comparisons if item["grade"] is not None)
            / sum(item["grade"] is not None for item in comparisons)
            if any(item["grade"] is not None for item in comparisons)
            else None
        ),
        "judge_cost": sum(
            json.loads(row["payload"])["judge_cost"]
            for row in DB.execute(
                "SELECT payload FROM evaluation_grades WHERE evaluation_id = ?",
                (run["run_id"],),
            )
        ),
        "straight_through": sum(
            item["agent"]["decision"] != "refer" for item in comparisons
        )
        / count
        if count
        else 0,
        "model_cost_per_claim": usage["cost"] / count if count else 0,
        "time_per_claim": usage["seconds"] / count if count else 0,
        "run_seconds": run.get("run_seconds", 0),
    }
    return run


@app.post("/api/claims/{claim_id}/evidence", operation_id="record_evidence")
def record_evidence(claim_id: str, evidence: Progress) -> dict:
    """Record a policy or manual section read during claim review."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim["status"] != "in_progress":
            raise HTTPException(409, "Claim is not in progress")
        claim.setdefault("evidence_read", []).append(evidence.message)
        add_activity(
            claim,
            activity_record(
                "lookup", "context", evidence.message, {"lookup": evidence.message}
            ),
        )
        save(claim)
        return claim


class RetryAttempt(BaseModel):
    attempt: int = Field(ge=1, le=2)


@app.post("/api/claims/{claim_id}/retry", operation_id="retry_claim")
def retry_claim(claim_id: str, retry: RetryAttempt) -> dict:
    """Return an undecided failed claim for retry or handler review."""
    with CLAIM_LOCK:
        claim = get_claim(claim_id)
        if claim["decision"] is not None:
            raise HTTPException(409, "A decided claim cannot be retried")
        claim["attempts"] = retry.attempt
        claim.pop("payout_calculation", None)
        claim["thread_id"] = str(uuid.uuid4())
        claim["status"] = "in_progress" if retry.attempt == 1 else "waiting"
        add_activity(
            claim,
            activity_record(
                "status",
                "UnderCover Agent",
                "Review will be retried."
                if retry.attempt == 1
                else "Two attempts failed; handler review is needed.",
            ),
        )
        save(claim)
        return claim


@app.post("/api/runs/{run_id}/items", operation_id="add_run_item")
def add_run_item(run_id: str, item: RunItem) -> dict:
    """Add a missed waiting claim to an active run plan."""
    run = get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    if any(existing["claim_id"] == item.claim_id for existing in run["items"]):
        return run
    run["items"].append({**item.model_dump(), "status": "to_do"})
    save_run(run)
    return run


@app.get("/", include_in_schema=False)
@app.get("/{path:path}", include_in_schema=False)
def serve_dashboard(path: str = ""):
    """Serve built dashboard assets and routes when a dashboard build exists."""
    index = DASHBOARD_DIST / "index.html"
    if not index.is_file():
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    if path == "api" or path.startswith("api/"):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    root = DASHBOARD_DIST.resolve()
    candidate = (root / path).resolve()
    if candidate.is_relative_to(root) and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(index)


handler = Mangum(app, lifespan="off")
