import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from psycopg_pool import ConnectionPool
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import database_url
from app.db import init_db
from app.service import ReservationError, reserve
from app.validation import InvalidRequest, parse_request

logger = logging.getLogger("lounge")


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool = ConnectionPool(database_url(), min_size=1, max_size=10, open=False)
    pool.open(wait=True, timeout=30)
    try:
        init_db(pool)
        app.state.pool = pool
        yield
    finally:
        pool.close()


app = FastAPI(title="Lounge reservations", lifespan=lifespan)


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status_code=status)


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    codes = {404: "not_found", 405: "method_not_allowed"}
    return error_response(exc.status_code, codes.get(exc.status_code, "http_error"), str(exc.detail))


@app.exception_handler(Exception)
async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error", exc_info=exc)
    return error_response(500, "internal_error", "internal server error")


@app.post("/lounge-reservations", status_code=201)
async def create_reservation(request: Request) -> Response:
    # Формат проверяется целиком до обращения к хранилищу и поиска по ключу.
    try:
        reservation_request = parse_request(
            request.headers.getlist("idempotency-key"), await request.body()
        )
    except InvalidRequest as exc:
        return error_response(400, "invalid_request", str(exc))

    # Работа с базой синхронная и блокирующая, поэтому выполняется в пуле
    # потоков: одновременные запросы действительно идут параллельно.
    try:
        body = await run_in_threadpool(reserve, request.app.state.pool, reservation_request)
    except ReservationError as exc:
        return error_response(exc.status, exc.code, exc.message)

    # Тело отдаётся ровно в том виде, в каком сохранено, поэтому повтор
    # возвращает те же байты.
    return Response(content=body, status_code=201, media_type="application/json")
