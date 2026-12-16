from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.errors import register_exception_handlers
from app.api.routes import router
from app.db.engine import create_engine, create_session_factory
from app.services.reservations import ReservationService
from app.settings import load_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = load_settings()
    engine = create_engine(database_url=settings.database_url)
    session_factory = create_session_factory(engine=engine)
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
