"""Stateless Neon Postgres connection helper (parameterised SQL only)."""

from contextlib import contextmanager
import psycopg

import config


@contextmanager
def get_connection():
    dsn = config.get_database_url()
    if not dsn:
        raise RuntimeError("DATABASE_URL environment variable is not set.")
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        yield conn


def check_db() -> bool:
    """Verify database connectivity with a lightweight parameter-free query."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT %s", (1,))
            row = cur.fetchone()
            return bool(row and row[0] == 1)
