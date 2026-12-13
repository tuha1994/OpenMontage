"""APIMART image provider for budgeted film takes."""
import base64
import math
import os
from pathlib import Path

import requests

from tools.base_tool import (
    BaseTool, Determinism, ExecutionMode, ResourceProfile, ResumeSupport,
    ToolResult, ToolRuntime, ToolTier,
)
from tools.fork._common.env import redact, require_env
from tools.provider_pricing import PriceQuoteRequired

from .client import ImageClient, billing, https_url


def reference_images(inputs):
    urls = list(inputs.get("image_urls") or [])
    if inputs.get("image_url"):
        urls.append(inputs["image_url"])
    if any(not https_url(url) for url in urls):
        raise ValueError("Reference image URLs must use HTTPS")
    paths = list(inputs.get("image_paths") or [])
    if inputs.get("image_path"):
        paths.append(inputs["image_path"])
    if len(urls) + len(paths) > 15:
        raise ValueError("APIMART accepts up to 15 reference images")
    total = 0
    for item in paths:
        path = Path(item)
        mime = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}.get(path.suffix.lower())
        if not mime:
            raise ValueError("Reference images must be PNG, JPEG or WebP")
        size = path.stat().st_size
        total += size
        if size > 20_000_000 or total > 256_000_000:
            raise ValueError("Reference images exceed APIMART size limits")
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        urls.append(f"data:image/{mime};base64,{encoded}")
    return urls


class ApimartGptImage(BaseTool):
    name = "apimart_gpt_image"
    capability = "image_generation"
    capabilities = ["generate_image", "text_to_image", "image_to_image"]
    provider = "apimart"
    tier = ToolTier.GENERATE
    runtime = ToolRuntime.API
    execution_mode = ExecutionMode.ASYNC
    determinism = Determinism.STOCHASTIC
    resume_support = ResumeSupport.FROM_CHECKPOINT
    resource_profile = ResourceProfile(network_required=True)
    dependencies = ["env:APIMART_IMAGE_MODEL", "env:APIMART_API_KEY", "env:APIMART_BASE_URL"]
    install_instructions = "Configure APIMART using .env.fork.example."
    best_for = ["Film concept art, storyboard panels and reference-guided keyframes"]
    side_effects = ["Submits a paid generation for a reserved film take", "Writes one image"]
    input_schema = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string"}, "model": {"type": "string"},
            "backend": {"const": "apimart"}, "aspect_ratio": {"type": "string"},
            "resolution": {"enum": ["1k", "2k", "4k"]}, "n": {"const": 1},
            "generation_mode": {"enum": ["generate", "edit"]},
            "image_urls": {"type": "array", "items": {"type": "string"}},
            "image_url": {"type": "string"}, "image_path": {"type": "string"},
            "image_paths": {"type": "array", "items": {"type": "string"}},
            "quoted_cost_usd": {"type": "number", "exclusiveMinimum": 0},
            "budget_usd": {"type": "number", "minimum": 0, "description": "Approved spending ceiling for this take."},
            "billing_currency": {"type": "string", "description": "Verified denomination of task.cost."},
            "task_id": {"type": "string"}, "output_path": {"type": "string"},
            "submit_only": {"type": "boolean"}, "request_id": {"type": "string"},
            "dry_run": {"type": "boolean"},
        },
    }
    output_schema = {"type": "object", "properties": {"task_id": {"type": "string"},
                     "output_path": {"type": "string"}, "cost": {"type": "number"},
                     "credits_cost": {"type": "number"}}}

    def __init__(self, transport=None):
        self.client = ImageClient(transport)

    def vouches_for_model(self, model):
        return bool(model) and model == os.environ.get("APIMART_IMAGE_MODEL", "").strip()

    def get_info(self):
        info = super().get_info()
        model = os.getenv("APIMART_IMAGE_MODEL", "").strip()
        info["model_catalog"] = {model: {"capability": self.capability}} if model else {}
        return info

    def supports_submission(self, backend, model):
        return backend == self.provider and self.vouches_for_model(model)

    def estimate_cost(self, inputs):
        amount = inputs.get("quoted_cost_usd")
        if type(amount) not in (int, float) or not math.isfinite(amount) or amount <= 0:
            raise PriceQuoteRequired("Provide the approved per-take APIMART quote in quoted_cost_usd")
        ceiling = inputs.get("budget_usd")
        if type(ceiling) not in (int, float) or not math.isfinite(ceiling) or ceiling < amount:
            raise PriceQuoteRequired("Approved budget_usd must cover the APIMART take quote")
        return amount

    def _payload(self, inputs, model):
        prompt = inputs.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("An image prompt is required")
        if inputs.get("generation_mode", "generate") not in ("generate", "edit"):
            raise ValueError("Unsupported APIMART generation mode")
        if type(inputs.get("n", 1)) is not int or inputs.get("n", 1) != 1:
            raise ValueError("Each film take produces one image")
        payload = {"model": model, "prompt": prompt, "n": 1, "official_fallback": False}
        if "aspect_ratio" in inputs:
            payload["size"] = inputs["aspect_ratio"]
        if "resolution" in inputs:
            if inputs["resolution"] not in ("1k", "2k", "4k"):
                raise ValueError("Unsupported image resolution")
            payload["resolution"] = inputs["resolution"]
        refs = reference_images(inputs)
        if inputs.get("generation_mode") == "edit" and not refs:
            raise ValueError("An edit requires reference images")
        if refs:
            payload["image_urls"] = refs
        return payload

    def dry_run(self, inputs):
        report = super().dry_run(inputs)
        try:
            model = require_env("APIMART_IMAGE_MODEL")
            if not self.supports_submission(inputs.get("backend", self.provider), inputs.get("model", model)):
                raise ValueError("Requested route differs from the configured APIMART route")
            self._payload(inputs, model)
            report["would_execute"] = report["estimated_cost_usd"] is not None and report["status"] == "available"
        except (OSError, TypeError, ValueError):
            report.update(would_execute=False, error="Invalid APIMART image request or configuration")
        return report

    def execute(self, inputs):
        if inputs.get("dry_run"):
            return ToolResult(success=True, data=self.dry_run(inputs))
        task_id = inputs.get("task_id")
        data = {}
        actual_usd = None
        try:
            model = require_env("APIMART_IMAGE_MODEL")
            if not self.supports_submission(inputs.get("backend", self.provider), inputs.get("model", model)):
                raise ValueError("Requested route differs from the configured APIMART route")
            if task_id is None:
                self.estimate_cost(inputs)
                if not inputs.get("submit_only") or not inputs.get("request_id"):
                    raise ValueError("Submit a budgeted take through FilmTasks.submit")
                task_id = self.client.submit(self._payload(inputs, model))
                return ToolResult(success=True, data={"task_id": task_id}, model=model, cost_usd=None)

            if not inputs.get("output_path"):
                raise ValueError("An output_path is required to resume the image task")
            data["task_id"] = task_id
            task = self.client.wait(task_id)
            data = {"task_id": task_id, **billing(task)}
            if inputs.get("billing_currency") == "USD":
                actual_usd = data.get("cost")
            if task["status"] != "completed":
                raise RuntimeError("APIMART task " + task["status"])
            path = self.client.save(task, Path(inputs["output_path"]))
            return ToolResult(success=True, data={**data, "output_path": str(path)},
                              artifacts=[str(path)], model=model, cost_usd=actual_usd)
        except TimeoutError:
            return ToolResult(success=False, error="APIMART operation timed out", data=data, cost_usd=actual_usd)
        except (TypeError, ValueError, RuntimeError, OSError, requests.RequestException) as exc:
            # File and streaming errors can contain credentials or signed URLs.
            message = "APIMART image transfer failed" if isinstance(exc, OSError) else str(exc)
            return ToolResult(success=False, error=redact(message, os.getenv("APIMART_API_KEY")),
                              data=data, cost_usd=actual_usd)
