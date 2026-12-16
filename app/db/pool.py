from psycopg_pool import ConnectionPool


def open_pool(*, database_url: str) -> ConnectionPool:
    pool = ConnectionPool(conninfo=database_url, min_size=1, max_size=10, open=False)
    pool.open(wait=True, timeout=30)
    return pool
