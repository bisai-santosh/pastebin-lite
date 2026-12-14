
import re
import time

from fastapi import HTTPException, Request

from app.config import TEST_MODE


MAX_DATETIME_MS = 253402300799999


def get_current_time_ms(request: Request) -> int:

    if TEST_MODE:

        test_now = request.headers.get("x-test-now-ms")

        if test_now is not None:

            try:
                if not re.fullmatch(r"[0-9]+", test_now):
                    raise ValueError

                timestamp = int(test_now)

                if not 0 <= timestamp <= MAX_DATETIME_MS:
                    raise ValueError

                return timestamp

            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid x-test-now-ms header",
                    headers={"Cache-Control": "no-store"}
                )

    return time.time_ns() // 1_000_000
