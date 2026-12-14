
import re
from urllib.parse import urlsplit

from fastapi import HTTPException, Request


def is_valid_host(host: str) -> bool:

    if not host:
        return False

    if not re.fullmatch(r"[A-Za-z0-9.:\[\]-]+", host):
        return False

    try:
        parsed = urlsplit(f"//{host}")

        # Accessing port also validates its range.
        _ = parsed.port

        return (
            parsed.hostname is not None
            and not parsed.username
            and not parsed.password
            and not parsed.path
        )

    except ValueError:
        return False


def build_paste_url(
    request: Request,
    paste_id: str
) -> str:

    forwarded_proto = request.headers.get(
        "x-forwarded-proto"
    )

    scheme = (
        forwarded_proto.split(",")[0].strip().lower()
        if forwarded_proto
        else request.url.scheme
    )

    if scheme not in ("http", "https"):
        scheme = request.url.scheme

    host = request.headers.get("host")

    if not is_valid_host(host or ""):
        host = request.url.netloc

    if (
        scheme not in ("http", "https")
        or not is_valid_host(host)
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid request origin"
        )

    return f"{scheme}://{host}/p/{paste_id}"
