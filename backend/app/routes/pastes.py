
import html

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

from app.crud import (
    create_paste,
    consume_paste,
    timestamp_to_datetime
)

from app.schemas import (
    PasteCreate,
    PasteCreateResponse,
    PasteResponse
)

from app.utils.time import get_current_time_ms
from app.utils.urls import build_paste_url


router = APIRouter()

NO_CACHE_HEADERS = {
    "Cache-Control": "no-store"
}


@router.post(
    "/api/pastes",
    response_model=PasteCreateResponse,
    status_code=201
)
def create_paste_endpoint(
    data: PasteCreate,
    request: Request
):

    now_ms = get_current_time_ms(request)

    # Validate the request origin before inserting.
    base_url = build_paste_url(request, "")

    try:
        paste = create_paste(data, now_ms)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    return JSONResponse(
        status_code=201,
        content={
            "id": str(paste.id),
            "url": base_url + str(paste.id)
        },
        headers=NO_CACHE_HEADERS
    )


@router.get(
    "/api/pastes/{paste_id}",
    response_model=PasteResponse
)
def get_paste_endpoint(
    paste_id: str,
    request: Request
):

    now_ms = get_current_time_ms(request)

    paste = consume_paste(paste_id, now_ms)

    if paste is None:
        raise HTTPException(
            status_code=404,
            detail="Paste not found",
            headers=NO_CACHE_HEADERS
        )

    response = PasteResponse(
        content=paste.content,
        remaining_views=paste.remaining_views,
        expires_at=timestamp_to_datetime(
            paste.expires_at_ms
        )
    )

    return JSONResponse(
        status_code=200,
        content=response.model_dump(mode="json"),
        headers=NO_CACHE_HEADERS
    )


@router.get(
    "/p/{paste_id}",
    response_class=HTMLResponse
)
def view_paste_endpoint(
    paste_id: str,
    request: Request
):

    now_ms = get_current_time_ms(request)

    paste = consume_paste(paste_id, now_ms)

    if paste is None:
        return HTMLResponse(
            content="""
            <!DOCTYPE html>
            <html lang="en">
                <head>
                    <meta charset="UTF-8">
                    <title>Paste not found</title>
                </head>
                <body>
                    <h1>Paste not found</h1>
                    <p>
                        This paste does not exist,
                        has expired, or has reached
                        its view limit.
                    </p>
                    <a href="/">Create a new paste</a>
                </body>
            </html>
            """,
            status_code=404,
            headers=NO_CACHE_HEADERS
        )

    safe_content = html.escape(paste.content)

    page = f"""
    <!DOCTYPE html>
    <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport"
                  content="width=device-width, initial-scale=1.0">

            <title>Pastebin Lite</title>

            <style>
                body {{
                    max-width: 900px;
                    margin: 40px auto;
                    padding: 20px;
                    font-family: system-ui, sans-serif;
                    background: #f5f5f5;
                    color: #222;
                }}

                pre {{
                    background: white;
                    padding: 24px;
                    border: 1px solid #ddd;
                    border-radius: 8px;
                    white-space: pre-wrap;
                    overflow-wrap: anywhere;
                    font-size: 15px;
                    line-height: 1.6;
                }}

                a {{
                    color: #2563eb;
                }}
            </style>
        </head>

        <body>
            <h1>Pastebin Lite</h1>

            <pre>{safe_content}</pre>

            <a href="/">Create a new paste</a>
        </body>
    </html>
    """

    return HTMLResponse(
        content=page,
        status_code=200,
        headers={
            **NO_CACHE_HEADERS,
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": (
                "default-src 'none'; "
                "style-src 'unsafe-inline'; "
                "base-uri 'none'; "
                "frame-ancestors 'none'"
            )
        }
    )
