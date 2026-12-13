"""Async tasks on BytePlus ModelArk and APIMart."""
import os
from urllib.parse import urlsplit

from tools.fork._common.download import download
from tools.fork._common.env import require_env
from tools.fork._common.http import request
from tools.fork._common.polling import poll_task


def payload(backend, model, inputs, refs):
    prompt = inputs["prompt"]
    body = {"model": model, "duration": inputs.get("duration", 5),
            "resolution": inputs.get("resolution", "720p")}
    ratio = inputs.get("aspect_ratio", "16:9")
    for _, value in refs:
        if not value.startswith(("https://", "asset://")):
            raise ValueError("HTTP video references require hosted media URLs or asset IDs")
    if backend == "byteplus":
        body["ratio"] = ratio
        body["content"] = [{"type": "text", "text": prompt}]
        for role, value in refs:
            key = role.removeprefix("reference_") + "_url" if role.startswith("reference_") else "image_url"
            body["content"].append({"type": key, key: {"url": value}, "role": role})
    else:
        body.update(size=ratio, prompt=prompt)
        for role, value in refs:
            if role in ("reference_audio", "reference_video"):
                body.setdefault(role.removeprefix("reference_") + "_urls", []).append(value)
            else:
                body.setdefault("image_with_roles", []).append({"url": value, "role": role})
    for option in ("seed", "generate_audio", "return_last_frame"):
        if option in inputs:
            body[option] = inputs[option]
    return body


class HttpBackend:
    def __init__(self, backend, transport):
        self.ark = backend == "byteplus"
        self.transport = transport
        key = require_env("BYTEPLUS_ARK_API_KEY" if self.ark else "APIMART_API_KEY")
        self.headers = {"Authorization": f"Bearer {key}"}
        base = (require_env("BYTEPLUS_ARK_BASE_URL") if self.ark else
                os.getenv("APIMART_BASE_URL", "https://api.apimart.ai/v1"))
        parsed = urlsplit(base)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
            raise ValueError("Provider base URL must use HTTPS")
        self.base = base.rstrip("/")
        self.create_path = "/contents/generations/tasks" if self.ark else "/videos/generations"

    def call(self, method, path, **kwargs):
        with request(self.transport, method, self.base + path, headers=self.headers,
                     allow_redirects=False, **kwargs) as response:
            if response.status_code >= 300:
                raise ValueError("Unexpected provider redirect")
            data = response.json()
        if not self.ark and data.get("code") != 200:
            raise ValueError("APIMart rejected the task request")
        return data

    def submit(self, body):
        result = self.call("POST", self.create_path, json=body)
        return result["id"] if self.ark else result["data"][0]["task_id"]

    def probe(self, task):
        result = self.call("GET", (self.create_path if self.ark else "/tasks") + "/" + task)
        data = result if self.ark else result["data"]
        status = data["status"]
        if status in ("submitted", "pending", "processing", "queued", "running"):
            return False, None
        if status not in ("succeeded", "completed"):
            raise RuntimeError("Video task failed or returned an unknown status")
        url = data["content"]["video_url"] if self.ark else data["result"]["videos"][0]["url"]
        if isinstance(url, list):
            url = url[0]
        if not isinstance(url, str) or not url.startswith("https://"):
            raise RuntimeError("Provider returned an invalid video URL")
        return True, url

    def finish(self, task, output, timeout):
        url = poll_task(task, self.probe, timeout=timeout, interval=3)
        download(self.transport, url, output)
