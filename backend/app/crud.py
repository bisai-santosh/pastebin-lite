from uuid import UUID, uuid4

from app.database import get_connection
from app.models import Paste
from app.schemas import PasteCreate
from app.utils.time import MAX_DATETIME_MS
from datetime import datetime, timezone, timedelta



def create_paste(
    data: PasteCreate,
    now_ms: int
) -> Paste:

    paste_id = uuid4()

    expires_at_ms = (
        now_ms + data.ttl_seconds * 1000
        if data.ttl_seconds is not None
        else None
    )

    if not 0 <= now_ms <= MAX_DATETIME_MS:
        raise ValueError("Invalid creation timestamp")

    if (
        expires_at_ms is not None
        and expires_at_ms > MAX_DATETIME_MS
    ):
        raise ValueError("Expiration timestamp is too large")

    query = """
        INSERT INTO pastes (
            id,
            content,
            created_at_ms,
            expires_at_ms,
            remaining_views
        )
        VALUES (%s, %s, %s, %s, %s)
        RETURNING
            id,
            content,
            created_at_ms,
            expires_at_ms,
            remaining_views;
    """

    with get_connection() as conn:
        row = conn.execute(
            query,
            (
                paste_id,
                data.content,
                now_ms,
                expires_at_ms,
                data.max_views
            )
        ).fetchone()

    return Paste(**row)


def consume_paste(
    paste_id: str,
    now_ms: int
) -> Paste | None:

    try:
        parsed_id = UUID(paste_id)
    except (ValueError, AttributeError, TypeError):
        return None

    query = """
        UPDATE pastes

        SET remaining_views = CASE
            WHEN remaining_views IS NULL THEN NULL
            ELSE remaining_views - 1
        END

        WHERE id = %s

        AND (
            expires_at_ms IS NULL
            OR expires_at_ms > %s
        )

        AND (
            remaining_views IS NULL
            OR remaining_views > 0
        )

        RETURNING
            id,
            content,
            created_at_ms,
            expires_at_ms,
            remaining_views;
    """

    with get_connection() as conn:
        row = conn.execute(
            query,
            (parsed_id, now_ms)
        ).fetchone()

    if row is None:
        return None

    return Paste(**row)



def timestamp_to_datetime(
    timestamp_ms: int | None
) -> datetime | None:

    if timestamp_ms is None:
        return None

    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)

    return epoch + timedelta(milliseconds=timestamp_ms)