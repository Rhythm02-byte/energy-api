from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import AwareDatetime, BaseModel, Field

from app import grid
from app.auth import require_token
from app.db import SCHEMA, connect

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Create the table on startup if it does not exist yet.
    with connect() as conn:
        conn.execute(SCHEMA)
    yield


app = FastAPI(title="Energy Data API", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Same as FastAPI's default 422, minus the echoed input: a value like Infinity
    # can't be written as JSON, so echoing it turned a 422 into a 500.
    errors = [{k: v for k, v in e.items() if k != "input"} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


class ReadingIn(BaseModel):
    device_id: str = Field(min_length=1)
    kwh: Annotated[float, Field(ge=0, allow_inf_nan=False)]
    timestamp: AwareDatetime


class Reading(ReadingIn):
    pass


def get_conn() -> Iterator[psycopg.Connection]:
    with connect() as conn:
        yield conn


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health(response: Response) -> dict[str, str]:
    # Liveness and readiness in one check: the API is only healthy if it can reach its database.
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
    except psycopg.OperationalError:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable", "database": "unreachable"}
    return {"status": "ok", "database": "ok"}


@app.get("/grid")
def live_grid() -> dict:
    # Public data, so no token. Upstream failures become a 502 instead of a crash.
    try:
        return grid.current_grid()
    except Exception as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Energy-Charts is unreachable right now.") from exc


@app.post(
    "/readings",
    status_code=status.HTTP_201_CREATED,
    response_model=Reading,
    dependencies=[Depends(require_token)],
)
def create_reading(payload: ReadingIn, conn: psycopg.Connection = Depends(get_conn)) -> Reading:
    conn.execute(
        "INSERT INTO readings (device_id, kwh, recorded_at) VALUES (%s, %s, %s)",
        (payload.device_id, payload.kwh, payload.timestamp),
    )
    conn.commit()
    return Reading(**payload.model_dump())


@app.get("/readings", response_model=list[Reading], dependencies=[Depends(require_token)])
def list_readings(conn: psycopg.Connection = Depends(get_conn)) -> list[Reading]:
    rows = conn.execute(
        "SELECT device_id, kwh, recorded_at FROM readings ORDER BY id"
    ).fetchall()
    return [Reading(device_id=d, kwh=k, timestamp=t) for d, k, t in rows]
