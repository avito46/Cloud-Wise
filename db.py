"""Stateless Neon Postgres connection helper and scenario storage (parameterised SQL only)."""

from contextlib import contextmanager
import json
import secrets
import psycopg
from psycopg.rows import dict_row

import config

_MAX_SCENARIO_ID_LEN = 64

_CREATE_SCENARIOS_SQL = """
CREATE TABLE IF NOT EXISTS scenarios (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
)
"""


@contextmanager
def get_connection():
    dsn = config.get_database_url()
    if not dsn:
        raise RuntimeError("DATABASE_URL environment variable is not set.")
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        yield conn


def check_db() -> bool:
    """Verify database connectivity with a lightweight query."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT %s", (1,))
            row = cur.fetchone()
            return bool(row and row[0] == 1)


def _init_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(_CREATE_SCENARIOS_SQL)


def save_scenario(name: str, payload: dict) -> str:
    """Persist a validated workload payload with a random unguessable ID."""
    scenario_id = secrets.token_urlsafe(12)
    clean_name = name.strip()[:80] or "Saved scenario"
    with get_connection() as conn:
        _init_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO scenarios (id, name, payload) VALUES (%s, %s, %s::jsonb)",
                (scenario_id, clean_name, json.dumps(payload)),
            )
        conn.commit()
    return scenario_id


def get_scenario(scenario_id: str) -> dict | None:
    """Fetch a saved scenario by ID; returns None if missing or invalid ID."""
    if not scenario_id or len(scenario_id) > _MAX_SCENARIO_ID_LEN:
        return None
    with get_connection() as conn:
        _init_schema(conn)
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT id, name, payload, created_at FROM scenarios WHERE id = %s",
                (scenario_id,),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def list_scenarios(limit: int = 50) -> list[dict]:
    """List recent saved scenarios (newest first) for comparison pickers."""
    with get_connection() as conn:
        _init_schema(conn)
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT id, name, created_at FROM scenarios ORDER BY created_at DESC LIMIT %s",
                (limit,),
            )
            rows = cur.fetchall()
    return [dict(row) for row in rows]
