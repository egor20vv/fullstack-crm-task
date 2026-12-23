"""Business rules checked by aggregates."""

from abc import ABC, abstractmethod


class BusinessRule(ABC):
    """Invariant that an aggregate can check before changing state."""

    @abstractmethod
    def check(self) -> None:
        """Validate the rule.

        Raises:
            DomainException: If the rule is violated.
        """
