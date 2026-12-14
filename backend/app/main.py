
import logging
from contextlib import asynccontextmanager

import psycopg

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from starlette.exceptions import (
    HTTPException as StarletteHTTPException
)

from starlette.concurrency import run_in_threadpool

from app.database import init_db, check_db_connection
from app.schemas import HealthResponse
from app.routes.pastes import router as paste_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):

    try:
        await run_in_threadpool(init_db)

        logger.info("Database initialised successfully")

    except (psycopg.Error, RuntimeError):
        logger.exception(
            "Startup database initialisation failed. "
            "Will retry on the next database request."
        )

    yield


app = FastAPI(
    title="Pastebin Lite",
    version="1.0.0",
    lifespan=lifespan
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):

    errors = [
        {
            "field": ".".join(
                str(part) for part in error["loc"]
            ),
            "message": error["msg"]
        }
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=400,
        content={
            "error": "Invalid request",
            "details": errors
        },
        headers={
            "Cache-Control": "no-store"
        }
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException
):

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail
        },
        headers={
            **(exc.headers or {}),
            "Cache-Control": "no-store"
        }
    )


@app.exception_handler(psycopg.Error)
async def database_exception_handler(
    request: Request,
    exc: psycopg.Error
):

    logger.error(
        "Database operation failed",
        exc_info=exc
    )

    return JSONResponse(
        status_code=503,
        content={
            "error": "Database unavailable"
        },
        headers={
            "Cache-Control": "no-store"
        }
    )


@app.get(
    "/api/healthz",
    response_model=HealthResponse
)
def health_check():

    try:
        if not check_db_connection():
            raise RuntimeError(
                "Database health check failed"
            )

        return JSONResponse(
            status_code=200,
            content={"ok": True},
            headers={
                "Cache-Control": "no-store"
            }
        )

    except Exception:

        logger.exception("Database health check failed")

        return JSONResponse(
            status_code=503,
            content={
                "ok": False,
                "error": "Database unavailable"
            },
            headers={
                "Cache-Control": "no-store"
            }
        )


app.include_router(paste_router)
