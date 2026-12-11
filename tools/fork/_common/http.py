"""Injectable transport shared by provider adapters."""
from typing import Protocol

import requests


class Transport(Protocol):
    def request(self, method: str, url: str, **kwargs) -> requests.Response: ...


def request(transport: Transport, method: str, url: str, **kwargs) -> requests.Response:
    kwargs.setdefault("timeout", 30)
    try:
        response = transport.request(method, url, **kwargs)
    except requests.RequestException as exc:
        raise RuntimeError(f"Provider transport failed ({type(exc).__name__})") from None
    if not response.ok:
        # Exception messages from requests may contain a signed URL or provider key.
        response.close()
        raise RuntimeError(f"Provider HTTP error {response.status_code}")
    return response
