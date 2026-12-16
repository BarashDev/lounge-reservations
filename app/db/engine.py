from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine


def create_engine(*, database_url: str) -> AsyncEngine:
    return create_async_engine(url=database_url, pool_size=10, max_overflow=0)


def create_session_factory(*, engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: объекты остаются читаемыми после COMMIT,
    # чтобы из них можно было собрать ответ.
    return async_sessionmaker(bind=engine, expire_on_commit=False)
