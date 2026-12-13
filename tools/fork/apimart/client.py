"""Single-submit HTTP client for the APIMART async image API."""
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import re
from urllib.parse import urlsplit

import requests
from PIL import Image

from tools.fork._common.download import download
from tools.fork._common.env import require_env
from tools.fork._common.http import request
from tools.fork._common.polling import poll_task


def valid_task_id(value):
    # One opaque URL path segment, including IDs returned on a previous run.
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,200}", value)


def https_url(value):
    if not isinstance(value, str):
        return False
    parts = urlsplit(value)
    return parts.scheme == "https" and bool(parts.hostname) and not parts.username and not parts.password


class ImageClient:
    def __init__(self, transport=None):
        self.transport = transport if transport is not None else requests

    def _api(self, method, path, **kwargs):
        base = require_env("APIMART_BASE_URL").rstrip("/")
        if not https_url(base) or urlsplit(base).query or urlsplit(base).fragment:
            raise ValueError("APIMART_BASE_URL must be an HTTPS API base URL")
        headers = {"Authorization": "Bearer " + require_env("APIMART_API_KEY")}
        with request(self.transport, method, base + path, headers=headers,
                     allow_redirects=False, **kwargs) as response:
            if not 200 <= response.status_code < 300:
                raise RuntimeError("Unexpected APIMART redirect")
            try:
                body = response.json()
            except ValueError:
                raise RuntimeError("Invalid APIMART JSON response") from None
        if not isinstance(body, dict) or body.get("code") != 200:
            raise RuntimeError("APIMART rejected the request")
        return body.get("data")

    def submit(self, payload):
        data = self._api("POST", "/images/generations", json=payload)
        if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
            raise RuntimeError("No confirmed APIMART task ID")
        task_id = data[0].get("task_id")
        if not valid_task_id(task_id):
            raise RuntimeError("Invalid APIMART task ID")
        return task_id

    def wait(self, task_id, **poll_options):
        if not valid_task_id(task_id):
            raise ValueError("Invalid APIMART task ID")

        def probe(current_id):
            task = self._api("GET", "/tasks/" + current_id)
            if not isinstance(task, dict) or task.get("id") != current_id:
                raise RuntimeError("APIMART returned a different task")
            status = task.get("status")
            if status in ("pending", "processing", "submitted"):
                return False, None
            if status not in ("completed", "failed", "cancelled"):
                raise RuntimeError("Unknown APIMART task status")
            return True, task

        return poll_task(task_id, probe, **poll_options)

    def save(self, task, path):
        try:
            url = task["result"]["images"][0]["url"][0]
        except (IndexError, KeyError, TypeError):
            raise RuntimeError("APIMART returned no image") from None
        if not https_url(url):
            raise RuntimeError("APIMART returned an invalid image URL")
        # Media hosts receive no API authorization header.
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as directory:
            temporary = download(self.transport, url, Path(directory) / "image")
            with Image.open(temporary) as image:
                expected = Image.registered_extensions().get(path.suffix.lower())
                if expected != image.format:
                    raise ValueError("Output extension differs from the APIMART image format")
                image.verify()
            os.link(temporary, path)
        return path


def billing(task):
    return {name: value for name in ("cost", "credits_cost")
            if type(value := task.get(name)) in (int, float) and math.isfinite(value) and value >= 0}
