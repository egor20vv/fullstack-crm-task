"""Identity within an isolated scenario run."""

from uuid import UUID

from pydantic import PositiveInt

from kernel.domain import ValueObject


class ScopedId(ValueObject):
    run_id: UUID
    value: PositiveInt
