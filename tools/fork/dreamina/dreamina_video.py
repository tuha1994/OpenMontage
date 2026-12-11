"""Dreamina video generation through an explicitly selected backend."""
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import requests

from tools.base_tool import (BaseTool, Determinism, ExecutionMode, ResourceProfile, ResumeSupport, ToolResult, ToolRuntime,
                             ToolStatus, ToolTier)
from tools.provider_pricing import PriceQuoteRequired
from .canvas import Canvas
from .http_backend import HttpBackend, payload
from .models import CATALOG, resolve
from .references import references


def ready(backend):
    if backend == "cli":
        return bool(shutil.which(os.getenv("DREAMINA_CLI_PATH", "dreamina-canvas")))
    if backend == "byteplus":
        return bool(os.getenv("BYTEPLUS_ARK_API_KEY") and os.getenv("BYTEPLUS_ARK_BASE_URL"))
    return backend == "apimart" and bool(os.getenv("APIMART_API_KEY"))


class DreaminaVideo(BaseTool):
    name = "dreamina_video"
    provider = "dreamina"
    capability = "video_generation"
    tier = ToolTier.GENERATE
    runtime = ToolRuntime.API
    determinism = Determinism.STOCHASTIC
    execution_mode = ExecutionMode.ASYNC
    supports = {"text_to_video": True, "image_to_video": True, "reference_to_video": True}
    capabilities = list(supports)
    resource_profile = ResourceProfile(network_required=True)
    resume_support = ResumeSupport.FROM_CHECKPOINT
    side_effects = ["uses the selected backend account credits", "writes a video file"]
    input_schema = {"type": "object", "properties": {
        "backend": {"enum": ["cli", "byteplus", "apimart"]},
        "model": {"type": "string", "enum": [*CATALOG["models"], "raw"]},
        "model_id": {"type": "string"}, "prompt": {"type": "string"},
        "canvas_project_id": {"type": "string"}, "credit_ceiling": {"type": "integer", "minimum": 0},
        "quoted_cost_usd": {"type": "number", "exclusiveMinimum": 0},
        "budget_usd": {"type": "number", "minimum": 0},
        "duration": {"type": ["integer", "string"]}, "aspect_ratio": {"type": "string"},
        "resolution": {"type": "string"}, "task_id": {"type": "string"},
        "output_path": {"type": "string"}, "submit_only": {"type": "boolean"},
        "dry_run": {"type": "boolean"}, "timeout": {"type": "integer", "minimum": 1},
        **{key: {"type": "string"} for key in (
            "reference_image_url", "reference_image_path", "last_image_url", "last_image_path")},
        **{f"reference_{media}_{kind}": {"type": "array", "items": {"type": "string"}}
           for media in ("image", "video", "audio") for kind in ("urls", "paths")},
    }}
    output_schema = {"type": "object", "properties": {
        "task_id": {"type": "string"}, "output_path": {"type": "string"}}}

    def __init__(self, transport=None, runner=subprocess.run):
        self.transport = transport if transport is not None else requests
        self.runner = runner

    def get_status(self):
        return ToolStatus.AVAILABLE if any(ready(b) for b in ("cli", "apimart", "byteplus")) else ToolStatus.UNAVAILABLE

    def supports_submission(self, backend, model):
        return ready(backend) and (model == "raw" or bool(CATALOG["models"].get(model, {}).get(backend)))

    def vouches_for_model(self, model):
        return model in CATALOG["models"]

    def estimate_cost(self, inputs):
        value = inputs.get("quoted_cost_usd")
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise PriceQuoteRequired("Supply the approved per-take quoted_cost_usd for this route")
        return float(value)

    def dry_run(self, inputs):
        result = super().dry_run(inputs)
        try:
            backend, model = resolve(inputs)
            result.update(backend=backend, model=model)
            if not ready(backend):
                raise ValueError("Selected Dreamina backend is unavailable")
            if not inputs.get("task_id"):
                self._budget(inputs)
                self._submission(inputs, backend, model)
            result["would_execute"] = True
        except (ValueError, TypeError) as exc:
            result.update(would_execute=False, error=str(exc))
        return result

    def _budget(self, inputs):
        estimate = self.estimate_cost(inputs)
        budget = inputs.get("budget_usd", inputs.get("budget_remaining_usd"))
        if type(budget) not in (int, float) or not math.isfinite(budget) or estimate > budget:
            raise ValueError("Remaining budget_usd must cover the approved per-take quote")
        return estimate

    @staticmethod
    def _submission(inputs, backend, model):
        if not isinstance(inputs.get("prompt"), str) or not inputs["prompt"].strip():
            raise ValueError("A prompt is required")
        duration = inputs.get("duration", 5)
        if not re.fullmatch(r"[1-9][0-9]*", str(duration)):
            raise ValueError("duration must be a positive integer")
        normalized = {**inputs, "duration": int(duration)}
        refs = references(normalized)
        if backend == "cli":
            Canvas.validate(normalized)
            return normalized, refs
        return payload(backend, model, normalized, refs)

    def execute(self, inputs):
        task = None
        data = {}
        model = None
        try:
            backend, model = resolve(inputs)
            data = {"backend": backend, "model": model}
            if inputs.get("dry_run"):
                report = self.dry_run(inputs)
                return ToolResult(success=report["would_execute"], data=report,
                                  error=report.get("error"), model=model)
            timeout = inputs.get("timeout", 600)
            if type(timeout) is not int or timeout <= 0:
                raise ValueError("timeout must be a positive integer")
            client = Canvas(self.runner, inputs) if backend == "cli" else HttpBackend(backend, self.transport)
            if not inputs.get("submit_only"):
                if not inputs.get("output_path"):
                    raise ValueError("A new output_path is required for download")
                output = Path(inputs["output_path"])
                if output.exists():
                    raise ValueError("Video output already exists")
            if "task_id" in inputs:
                task = inputs["task_id"]
            else:
                submission = self._submission(inputs, backend, model)
                data["estimated_cost_usd"] = self._budget(inputs)
                task = (client.submit(model, *submission) if backend == "cli" else
                        client.submit(submission))
            if not isinstance(task, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,255}", task):
                raise ValueError("Invalid provider task ID")
            data["task_id"] = task
            if not inputs.get("submit_only"):
                output.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=output.parent) as directory:
                    staged = Path(directory) / "video.mp4"
                    client.finish(task, staged, timeout)
                    if not staged.is_file() or not staged.stat().st_size:
                        raise ValueError("Provider download contained no video")
                    os.link(staged, output)
                data["output_path"] = str(output)
                return ToolResult(True, data, artifacts=[str(output)], model=model, cost_usd=None)
            return ToolResult(True, data, model=model, cost_usd=None)
        except (KeyError, IndexError, TypeError):
            message = "Invalid video input or provider receipt"
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
            # Provider errors and subprocess exceptions can contain signed URLs, prompts or arguments.
            from tools.fork._common.env import redact
            if isinstance(exc, (OSError, subprocess.SubprocessError, requests.RequestException)):
                message = f"Video provider operation failed ({type(exc).__name__})"
            else:
                message = redact(str(exc), os.getenv("APIMART_API_KEY"), os.getenv("BYTEPLUS_ARK_API_KEY"))
        return ToolResult(False, data, error=message, model=model, cost_usd=None)
