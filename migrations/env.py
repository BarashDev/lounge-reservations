import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from app.db.engine import create_engine
from app.db.models import Base
from app.settings import load_settings

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

DATABASE_URL = load_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=DATABASE_URL, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def apply_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_engine(database_url=DATABASE_URL)
    async with engine.connect() as connection:
        await connection.run_sync(apply_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
