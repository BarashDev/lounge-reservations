from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.errors import register_exception_handlers
from app.api.routes import router
from app.db.migrations import apply_migrations
from app.db.pool import open_pool
from app.services.reservations import ReservationService
from app.settings import load_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = load_settings()
    pool = open_pool(database_url=settings.database_url)
    try:
        apply_migrations(pool=pool)
        app.state.reservation_service = ReservationService(pool=pool)
        yield
    finally:
        pool.close()


def create_app() -> FastAPI:
    app = FastAPI(title="Lounge reservations", lifespan=lifespan)
    app.include_router(router)
    register_exception_handlers(app=app)
    return app


app = create_app()
