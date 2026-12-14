
import threading

import psycopg
from psycopg.rows import dict_row

from app.config import DATABASE_URL


_db_initialized = False
_db_init_lock = threading.Lock()


CREATE_PASTES_TABLE = """
CREATE TABLE IF NOT EXISTS pastes (
    id UUID PRIMARY KEY,
    content TEXT NOT NULL,
    created_at_ms BIGINT NOT NULL,
    expires_at_ms BIGINT,
    remaining_views INTEGER,

    CHECK (char_length(content) > 0),
    CHECK (
        remaining_views IS NULL
        OR remaining_views >= 0
    ),
    CHECK (
        expires_at_ms IS NULL
        OR expires_at_ms > created_at_ms
    )
);
"""


def _connect():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")

    return psycopg.connect(
        DATABASE_URL,
        row_factory=dict_row,
        connect_timeout=10,
        prepare_threshold=None
    )


def init_db():
    global _db_initialized

    if _db_initialized:
        return

    with _db_init_lock:

        if _db_initialized:
            return

        with _connect() as conn:

            conn.execute(
                "SELECT pg_advisory_xact_lock(%s)",
                (824701,)
            )

            conn.execute(CREATE_PASTES_TABLE)

        _db_initialized = True


def get_connection():
    init_db()
    return _connect()


def check_db_connection():
    with get_connection() as conn:

        result = conn.execute(
            "SELECT 1 AS healthy"
        ).fetchone()

        return result["healthy"] == 1
