"""The agent's runs over the queue, each with its to-do list and its summary."""

import json
import sqlite3

from fastapi import APIRouter, HTTPException

from backend import db
from backend.models import NewRun, NewSummary, NewTodos, Run

router = APIRouter()


def to_run(row: sqlite3.Row) -> Run:
    """Build a run from its row."""
    return Run.model_validate(dict(row) | {"todos": json.loads(row["todos"])})


def require_open(connection: sqlite3.Connection, run_id: int) -> None:
    """Answer 404 for an unknown run and 409 for a finished one."""
    row = connection.execute(
        "SELECT finished_at FROM runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"Run {run_id} not found")
    if row["finished_at"]:
        raise HTTPException(409, f"Run {run_id} is finished")


@router.post("/api/runs", operation_id="start_run")
def start_run(run: NewRun) -> Run:
    """Start a run of the agent over the queue, capped at a number of claims."""
    with db.connect() as connection:
        row = connection.execute(
            "INSERT INTO runs (max_claims, todos, started_at) VALUES (?, '[]', ?)"
            " RETURNING *",
            (run.max_claims, db.now()),
        ).fetchone()
    return to_run(row)


@router.get("/api/runs/current", operation_id="get_current_run")
def get_current_run() -> Run | None:
    """Get the latest run with its to-do list and summary, or null before the first."""
    with db.connect() as connection:
        row = connection.execute(
            "SELECT * FROM runs ORDER BY run_id DESC LIMIT 1"
        ).fetchone()
    return to_run(row) if row else None


@router.put("/api/runs/{run_id}/todos", operation_id="update_todos")
def update_todos(run_id: int, todos: NewTodos) -> Run:
    """Replace the to-do list of a run that has not finished."""
    with db.connect() as connection:
        require_open(connection, run_id)
        row = connection.execute(
            "UPDATE runs SET todos = ? WHERE run_id = ? RETURNING *",
            (json.dumps([todo.model_dump() for todo in todos.todos]), run_id),
        ).fetchone()
    return to_run(row)


@router.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int, finish: NewSummary) -> Run:
    """Finish a run with its summary for the handlers."""
    with db.connect() as connection:
        require_open(connection, run_id)
        row = connection.execute(
            "UPDATE runs SET summary = ?, finished_at = ? WHERE run_id = ? RETURNING *",
            (finish.summary, db.now(), run_id),
        ).fetchone()
    return to_run(row)
