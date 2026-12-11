"""Publish a completed download atomically."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .http import request


def download(transport, url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with request(transport, "GET", url, stream=True) as response:
        with NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
            temporary = Path(handle.name)
        try:
            with temporary.open("wb") as target:
                for chunk in response.iter_content(chunk_size=65536):
                    target.write(chunk)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return destination
