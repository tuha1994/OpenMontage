"""APIMart GPT Image 2 adapter with durable, resumable task polling."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from jsonschema import validate

from tools.base_tool import (
    BaseTool, Determinism, ResourceProfile, ResumeSupport, RetryPolicy,
    ToolResult, ToolRuntime, ToolStability, ToolStatus, ToolTier,
)
from tools.provider_jobs import download, request_json, save_job
from tools.provider_pricing import PriceQuoteRequired
from tools.schema_media import local_image


API_ROOT = "https://api.apimart.ai/v1"
MODEL = "gpt-image-2"
MAX_IMAGE_BYTES = 20 * 1024 * 1024


class APIMartImage(BaseTool):
    name = "apimart_image"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    stability = ToolStability.BETA
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    capability = "image_generation"
    provider = "apimart"
    capabilities = ["text_to_image", "image_edit"]
    supports = {"image_edit": True, "multiple_reference_images": True}
    best_for = ["GPT Image 2 through APIMart", "reference image editing"]
    dependencies = ["env:APIMART_API_KEY"]
    install_instructions = "Set APIMART_API_KEY in .env for APIMart access."
    agent_skills = ["provider-model-refresh"]
    resource_profile = ResourceProfile(network_required=True)
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_CHECKPOINT
    side_effects = ["submits a paid APIMart task", "writes image and task checkpoint"]
    user_visible_verification = ["Open the downloaded image"]

    input_schema = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "model": {"type": "string", "enum": [MODEL], "default": MODEL},
            "n": {"type": "integer", "const": 1, "default": 1},
            "size": {"type": "string"},
            "aspect_ratio": {"type": "string"},
            "resolution": {"type": "string", "enum": ["1k", "2k", "4k"]},
            "image_url": {"type": "string"},
            "image_urls": {"type": "array", "items": {"type": "string"}, "maxItems": 15},
            "image_path": {"type": "string"},
            "image_paths": {"type": "array", "items": {"type": "string"}, "maxItems": 15},
            "generation_mode": {"type": "string", "enum": ["generate", "edit"]},
            "official_fallback": {"type": "boolean", "default": False},
            "output_path": {"type": "string"},
            "job_path": {"type": "string"},
            "resume_job": {"type": "object"},
            "poll_timeout": {"type": "number", "minimum": 0},
            "poll_interval": {"type": "number", "exclusiveMinimum": 0},
        },
    }

    def get_status(self) -> ToolStatus:
        return ToolStatus.AVAILABLE if os.getenv("APIMART_API_KEY", "").strip() else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        raise PriceQuoteRequired("APIMart GPT Image 2 price varies by account and resolution; obtain a quote")

    @staticmethod
    def _job_path(inputs: dict[str, Any]) -> str:
        return str(inputs.get("job_path") or Path(inputs.get("output_path") or "apimart_image.png").with_suffix(".apimart-job.json"))

    def build_request(self, inputs: dict[str, Any]) -> dict[str, Any]:
        validate(inputs, self.input_schema)
        if not inputs.get("prompt"):
            raise ValueError("prompt is required for a new APIMart task")
        if inputs.get("size") and inputs.get("aspect_ratio") and inputs["size"] != inputs["aspect_ratio"]:
            raise ValueError("size and aspect_ratio disagree")
        refs = list(inputs.get("image_urls") or [])
        if inputs.get("image_url"):
            refs.append(inputs["image_url"])
        paths = list(inputs.get("image_paths") or [])
        if inputs.get("image_path"):
            paths.insert(0, inputs["image_path"])
        if len(refs) + len(paths) > 15:
            raise ValueError("APIMart accepts at most 15 reference images")
        for path in paths:
            if Path(path).stat().st_size > MAX_IMAGE_BYTES:
                raise ValueError("APIMart reference image exceeds 20 MB")
            refs.append(local_image(path))
        for ref in refs:
            if ref.startswith("data:") and len(ref) > (MAX_IMAGE_BYTES * 4 // 3) + 256:
                raise ValueError("APIMart reference image exceeds 20 MB")
            if not (ref.startswith("https://") or ref.startswith("data:")):
                raise ValueError("APIMart references must be HTTPS URLs or data URIs")
        if inputs.get("generation_mode") == "edit" and not refs:
            raise ValueError("Edit requires at least one reference image")
        if inputs.get("generation_mode") == "generate" and refs:
            raise ValueError("Generate cannot include reference images")
        payload: dict[str, Any] = {
            "model": MODEL, "prompt": inputs["prompt"], "n": 1,
            "official_fallback": inputs.get("official_fallback", False),
        }
        size = inputs.get("size") or inputs.get("aspect_ratio")
        if size:
            payload["size"] = size
        if inputs.get("resolution"):
            payload["resolution"] = inputs["resolution"]
        if refs:
            payload["image_urls"] = refs
        return payload

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        job = dict(inputs.get("resume_job") or {})
        try:
            key = os.getenv("APIMART_API_KEY", "").strip()
            if not key:
                raise ValueError(self.install_instructions)
            validate(inputs, self.input_schema)
            timeout = float(inputs.get("poll_timeout", 600))
            interval = float(inputs.get("poll_interval", 2))
            if timeout < 0 or interval <= 0:
                raise ValueError("Invalid polling bounds")
            headers = {"Authorization": f"Bearer {key}"}
            if not job:
                body = request_json("POST", f"{API_ROOT}/images/generations", headers=headers, json=self.build_request(inputs))
                if body.get("code") != 200:
                    raise RuntimeError(f"APIMart submission rejected: {body.get('error') or body.get('code')}")
                task_id = (body.get("data") or [{}])[0].get("task_id")
                if not task_id:
                    raise RuntimeError("APIMart submission did not return task_id")
                job = {"provider": self.provider, "model": MODEL, "task_id": task_id}
                save_job(self._job_path(inputs), job)
            if job.get("provider") != self.provider or job.get("model") != MODEL or not job.get("task_id"):
                raise ValueError("APIMart resume job is invalid")
            task_id = job["task_id"]
            if not isinstance(task_id, str) or not task_id.isascii() or not all(c.isalnum() or c in "-_" for c in task_id):
                raise ValueError("Invalid APIMart task_id")
            deadline = time.monotonic() + timeout
            while True:
                body = request_json("GET", f"{API_ROOT}/tasks/{task_id}", headers=headers)
                data = body.get("data") or {}
                if body.get("code") != 200:
                    raise RuntimeError(f"APIMart task query rejected: {body.get('error') or body.get('code')}")
                status = data.get("status")
                if status == "completed":
                    break
                if status in {"failed", "cancelled"}:
                    raise RuntimeError(f"APIMart task failed: {data.get('error') or 'no detail'}")
                if status not in {"pending", "submitted", "processing"}:
                    raise RuntimeError(f"Unexpected APIMart task status: {status}")
                if time.monotonic() >= deadline:
                    raise TimeoutError("APIMart task is still pending; resume with resume_job, do not resubmit")
                time.sleep(min(interval, max(0, deadline - time.monotonic())))
            image = data["result"]["images"][0]
            if image.get("expires_at") and image["expires_at"] <= time.time():
                raise RuntimeError("APIMart image URL has expired")
            path = Path(inputs.get("output_path") or "apimart_image.png")
            download(image["url"][0], path)
            actual_cost = data.get("cost")
            return ToolResult(
                success=True,
                data={"provider": self.provider, "model": MODEL, "output": str(path),
                      "task_id": task_id, "resume_job": job,
                      "cost_status": "reported" if isinstance(actual_cost, (int, float)) else "unquoted"},
                artifacts=[str(path)], model=MODEL,
                cost_usd=float(actual_cost) if isinstance(actual_cost, (int, float)) else None,
            )
        except Exception as exc:
            return ToolResult(success=False, error=f"APIMart image failed: {exc}",
                              data={"resume_job": job} if job else {}, cost_usd=None if job else 0.0)
