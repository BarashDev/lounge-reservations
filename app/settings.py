import os

DEFAULT_DATABASE_URL = "postgresql+asyncpg://lounge:lounge@localhost:55432/lounge"


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
