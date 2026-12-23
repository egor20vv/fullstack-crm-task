"""Dishka request-scoped sessions and SQL transaction boundary."""

from collections.abc import AsyncIterator

from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from kernel.domain import IUnitOfWork


class SqlUnitOfWork(IUnitOfWork):
    """Use the same session for all repositories in a request."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def commit(self) -> None:
        """Commit all changes of the use case."""
        await self.session.commit()

    async def rollback(self) -> None:
        """Discard all changes of the use case."""
        await self.session.rollback()


class DatabaseProvider(Provider):
    """Own the process engine and request transaction resources."""

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    @provide(scope=Scope.APP)
    async def engine(self) -> AsyncIterator[AsyncEngine]:
        """Create the engine with serializable transactions."""
        engine = create_async_engine(
            self.url, isolation_level="SERIALIZABLE", pool_pre_ping=True
        )
        try:
            yield engine
        finally:
            await engine.dispose()

    @provide(scope=Scope.APP)
    def session_factory(self, engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
        """Create a session factory for request-scoped sessions."""
        return async_sessionmaker(engine, expire_on_commit=False)

    @provide(scope=Scope.REQUEST)
    async def session(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> AsyncIterator[AsyncSession]:
        """Close the session and roll back uncommitted changes on exit."""
        async with session_factory() as session:
            yield session

    @provide(scope=Scope.REQUEST)
    def unit_of_work(self, session: AsyncSession) -> IUnitOfWork:
        """Expose the transaction port to both application modules."""
        return SqlUnitOfWork(session)
