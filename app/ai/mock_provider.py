from collections import deque

from .schemas import Reply, Request


class MockProvider:
    name = "mock"
    billable = False

    def __init__(self, *fixtures: Reply | Exception):
        self._fixtures = deque(fixtures)
        self.calls = 0

    def generate(self, request: Request) -> Reply:
        self.calls += 1
        if not self._fixtures:
            return Reply(provider=self.name, model=request.config.model,
                         output={"ok": True}, usage={"input_tokens": 10, "output_tokens": 2},
                         provider_request_id=f"mock-{self.calls}")
        fixture = self._fixtures.popleft()
        if isinstance(fixture, Exception):
            raise fixture
        return fixture
