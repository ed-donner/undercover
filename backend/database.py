"""Database connections shared by the backend and LangGraph checkpointer."""

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine, RowMapping
from sqlalchemy.pool import NullPool, StaticPool


class Result:
    """Small compatibility wrapper for the backend's row-oriented queries."""

    def __init__(self, rows: list[RowMapping], rowcount: int) -> None:
        self.rows = rows
        self.rowcount = rowcount

    def fetchone(self) -> dict | None:
        return CompatibleRow(self.rows[0]) if self.rows else None

    def __iter__(self) -> Iterator[dict]:
        return iter(CompatibleRow(row) for row in self.rows)


class CompatibleRow(dict):
    """Allow both named and positional access used by older backend code."""

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class Database:
    """Execute parameterized SQL through the configured SQLAlchemy engine."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def execute(self, statement: str, parameters: tuple | dict = ()) -> Result:
        """Execute one statement and materialize rows before closing the connection."""
        with self.engine.begin() as connection:
            return execute(connection, statement, parameters)

    @contextmanager
    def transaction(self) -> Iterator["DatabaseTransaction"]:
        """Run related database operations in one committed transaction."""
        with self.engine.begin() as connection:
            yield DatabaseTransaction(connection)

    def commit(self) -> None:
        """Keep the old commit call; each statement commits atomically."""


class DatabaseTransaction:
    """Execute multiple backend statements on one transaction connection."""

    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def execute(self, statement: str, parameters: tuple | dict = ()) -> Result:
        """Run one parameterized statement inside the open transaction."""
        return execute(self.connection, statement, parameters)


def execute(connection: Connection, statement: str, parameters: tuple | dict) -> Result:
    """Translate positional placeholders and execute using one connection."""
    if isinstance(parameters, tuple):
        index = 0

        def replace(_: re.Match) -> str:
            nonlocal index
            name = f"p{index}"
            index += 1
            return f":{name}"

        statement = re.sub(r"\?", replace, statement)
        values = {f"p{i}": value for i, value in enumerate(parameters)}
    else:
        values = parameters
    result = connection.execute(text(statement), values)
    rows = list(result.mappings()) if result.returns_rows else []
    return Result(rows, result.rowcount)


def create_database(url: str | None = None, initialize_schema: bool = True) -> Database:
    """Create a local or Supabase database engine with Lambda-safe pooling."""
    url = url or os.getenv("DATABASE_URL") or "sqlite:///:memory:"
    is_lambda = bool(os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql+"):
        if initialize_schema and not is_lambda:
            setup_engine = create_engine(url, pool_size=1, max_overflow=0)
            with setup_engine.begin() as connection:
                connection.execute(text("CREATE SCHEMA IF NOT EXISTS undercover"))
            setup_engine.dispose()
        options: dict[str, Any] = {"options": "-c search_path=undercover"}
        if is_lambda:
            options["prepare_threshold"] = None
            engine = create_engine(
                url,
                poolclass=NullPool,
                pool_pre_ping=True,
                connect_args=options,
            )
        else:
            engine = create_engine(
                url,
                pool_size=4,
                max_overflow=0,
                pool_pre_ping=True,
                pool_recycle=300,
                connect_args=options,
            )
    elif is_lambda:
        engine = create_engine(
            url,
            poolclass=NullPool,
            connect_args={"check_same_thread": False},
        )
    else:
        engine = create_engine(
            url,
            poolclass=NullPool if is_lambda else StaticPool,
            connect_args={"check_same_thread": False},
        )
    return Database(engine)
