from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.errors import register_exception_handlers
from app.api.routes import router
from app.services.reservations import ReservationService
from app.settings import get_database_url


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Конкурентная логика рассчитана на READ COMMITTED, не полагаемся на настройки сервера.
    engine = create_async_engine(url=get_database_url(), isolation_level="READ COMMITTED")
    # Ответ собирается из резерва уже после COMMIT, поэтому объекты не должны истекать.
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    app.state.reservation_service = ReservationService(session_factory=session_factory)
    try:
        yield
    finally:
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="Lounge reservations", lifespan=lifespan)
    app.include_router(router)
    register_exception_handlers(app=app)
    return app


app = create_app()
