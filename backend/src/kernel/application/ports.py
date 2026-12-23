"""Application ports that are not aggregate repositories."""

from abc import ABC, abstractmethod
from datetime import timedelta


class IKeyValueStore[TKey, TValue](ABC):
    """Cache, session or other key-value persistence."""

    @abstractmethod
    async def get(self, key: TKey) -> TValue | None:
        """Return a value or ``None`` if it is missing."""

    @abstractmethod
    async def set(
        self,
        key: TKey,
        value: TValue,
        ttl: timedelta | None = None,
    ) -> None:
        """Store a value, optionally with a time to live."""

    @abstractmethod
    async def delete(self, key: TKey) -> None:
        """Remove a value if it exists."""
