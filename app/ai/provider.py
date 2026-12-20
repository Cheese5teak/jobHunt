from typing import Protocol

from .schemas import Reply, Request


class Provider(Protocol):
    name: str
    billable: bool

    def generate(self, request: Request) -> Reply:
        """Respect request bounds. Return one response or raise a typed failure."""
        ...
