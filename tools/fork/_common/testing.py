"""Deterministic HTTP and command substitutes for offline adapter tests."""
from collections import deque


class FakeTransport:
    def __init__(self, responses):
        self.responses = deque(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        response = self.responses.popleft()
        if isinstance(response, Exception):
            raise response
        return response


class FakeRunner:
    def __init__(self, results):
        self.results = deque(results)
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((tuple(args), kwargs))
        result = self.results.popleft()
        if isinstance(result, Exception):
            raise result
        return result
