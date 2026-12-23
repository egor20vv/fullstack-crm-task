"""In-process background task registry."""

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any


logger = logging.getLogger(__name__)


class TaskManager:
    """Tracks asyncio tasks created by the process.

    Inject via DI. Do not use a process-wide singleton.
    """

    def __init__(self) -> None:
        """Create an empty registry."""
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    def spawn(
        self,
        coro: Coroutine[Any, Any, object],
        *,
        name: str,
    ) -> asyncio.Task[Any]:
        """Start a task and remember it by ``name``."""
        if name in self._tasks:
            raise ValueError(f"Task '{name}' already exists")

        task = asyncio.create_task(coro, name=name)
        self._tasks[name] = task
        task.add_done_callback(self._forget)
        return task

    def get(self, name: str) -> asyncio.Task[Any] | None:
        """Return a running task by name."""
        return self._tasks.get(name)

    def names(self) -> list[str]:
        """Return names of tracked tasks."""
        return list(self._tasks)

    async def cancel(self, name: str) -> None:
        """Cancel one task and wait until it finishes."""
        task = self._tasks.get(name)
        if task is None:
            return
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def cancel_all(self) -> None:
        """Cancel every tracked task."""
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _forget(self, task: asyncio.Task[Any]) -> None:
        self._tasks.pop(task.get_name(), None)
        if task.cancelled():
            return
        exception = task.exception()
        if exception is not None:
            logger.exception(
                "Background task %s failed",
                task.get_name(),
                exc_info=exception,
            )
