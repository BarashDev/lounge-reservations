import os

# Совпадает с docker-compose.yml: PostgreSQL проброшен на localhost:55432.
DEFAULT_DATABASE_URL = "postgresql://lounge:lounge@localhost:55432/lounge"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
