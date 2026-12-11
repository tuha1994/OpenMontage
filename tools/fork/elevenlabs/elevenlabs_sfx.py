"""Generate one MP3 cue with the synchronous ElevenLabs sound effects API."""

import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests

from tools.base_tool import BaseTool, Determinism, ResourceProfile, ToolResult, ToolRuntime, ToolTier
from tools.fork._common.env import redact, require_env
from tools.fork._common.http import request
from tools.provider_pricing import PriceQuoteRequired


class ElevenLabsSFX(BaseTool):
    name = "elevenlabs_sfx"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    provider = "elevenlabs"
    capability = "sound_effects"
    capabilities = ["generate_sfx"]
    runtime = ToolRuntime.API
    determinism = Determinism.STOCHASTIC
    resource_profile = ResourceProfile(network_required=True)
    dependencies = ["env:ELEVENLABS_API_KEY", "env:ELEVENLABS_SFX_MODEL"]
    install_instructions = "Set ELEVENLABS_API_KEY and the approved ELEVENLABS_SFX_MODEL."
    supports = {"loop": True}
    side_effects = ["charges ElevenLabs credits", "creates an MP3 cue at output_path"]
    user_visible_verification = ["Audition the effect against its cue on the timeline."]
    input_schema = {
        "type": "object",
        "required": ["prompt", "output_path", "quoted_cost_usd", "budget_usd"],
        "properties": {
            "prompt": {"type": "string", "minLength": 1},
            "dry_run": {"type": "boolean", "description": "Validate the cue without submitting it."},
            "output_path": {"type": "string", "description": "New MP3 cue file."},
            "duration_seconds": {"type": "number", "minimum": 0.5, "maximum": 30},
            "loop": {"type": "boolean"},
            "prompt_influence": {"type": "number", "minimum": 0, "maximum": 1},
            "model": {"type": "string", "description": "Must match the configured model."},
            "quoted_cost_usd": {"type": "number", "exclusiveMinimum": 0,
                                "description": "Approved account-specific USD quote for this cue."},
            "budget_usd": {"type": "number", "minimum": 0,
                           "description": "Approved spending cap for this cue in USD. FilmTasks also enforces project budget."},
        },
    }

    def __init__(self, transport=None):
        self.transport = requests if transport is None else transport

    def supports_submission(self, backend, model):
        configured = os.environ.get("ELEVENLABS_SFX_MODEL", "").strip()
        return backend == "api" and bool(configured) and model == configured

    def estimate_cost(self, inputs):
        # The API reports billed characters. Their USD value depends on the account.
        quote = inputs.get("quoted_cost_usd")
        if type(quote) not in (int, float) or not math.isfinite(quote) or quote <= 0:
            raise PriceQuoteRequired("A positive finite ElevenLabs USD quote is required for this cue")
        budget = inputs.get("budget_usd")
        if type(budget) not in (int, float) or not math.isfinite(budget) or quote > budget:
            raise PriceQuoteRequired("An explicit budget_usd must cover the approved quote")
        return quote

    def _prepare(self, inputs):
        model = require_env("ELEVENLABS_SFX_MODEL")
        if not self.supports_submission(inputs.get("backend", "api"), inputs.get("model", model)):
            raise ValueError("Requested ElevenLabs backend/model differs from configured route")
        prompt = inputs.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("A nonempty sound effect prompt is required")
        payload = {"text": prompt, "model_id": model}
        for name, lower, upper in (("duration_seconds", 0.5, 30), ("prompt_influence", 0, 1)):
            if name in inputs:
                value = inputs[name]
                if type(value) not in (float, int) or not lower <= value <= upper:
                    raise ValueError(f"{name} must be a number between {lower} and {upper}")
                payload[name] = value
        if "loop" in inputs:
            if not isinstance(inputs["loop"], bool):
                raise ValueError("loop must be a boolean")
            payload["loop"] = inputs["loop"]
        path = inputs.get("output_path")
        if not isinstance(path, (str, Path)) or Path(path).suffix.lower() != ".mp3":
            raise ValueError("output_path must name a new MP3 file")
        if Path(path).exists():
            raise ValueError("output_path already exists")
        return payload, Path(path)

    def dry_run(self, inputs):
        result = super().dry_run(inputs)
        try:
            payload, _ = self._prepare(inputs)
            result["model"] = payload["model_id"]
            result["would_execute"] = result["status"] == "available" and result["estimated_cost_usd"] is not None
        except ValueError as exc:
            result.update(would_execute=False, error=str(exc))
        except OSError:
            result.update(would_execute=False, error="Cannot inspect the output path")
        return result

    def execute(self, inputs):
        if type(inputs.get("dry_run", False)) is not bool:
            return ToolResult(success=False, error="dry_run must be a boolean")
        if inputs.get("dry_run"):
            preview = self.dry_run(inputs)
            return ToolResult(success=preview["would_execute"], data=preview,
                              error=preview.get("error") or preview.get("quote_reason"))
        key = ""
        temporary = None
        try:
            key = require_env("ELEVENLABS_API_KEY")
            payload, path = self._prepare(inputs)
            estimate = self.estimate_cost(inputs)
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                with request(self.transport, "POST", "https://api.elevenlabs.io/v1/sound-generation",
                             headers={"xi-api-key": key}, json=payload,
                             params={"output_format": "mp3_44100_128"}, allow_redirects=False,
                             timeout=(10, 120)) as response:
                    mime = response.headers.get("Content-Type", "").partition(";")[0].lower()
                    if response.status_code != 200 or mime not in {"audio/mpeg", "audio/mp3"} or not response.content:
                        raise ValueError("ElevenLabs did not return an MP3 sound effect")
                    handle.write(response.content)
                    request_id = response.headers.get("request-id") or inputs.get("request_id")
                    characters = response.headers.get("character-cost")
            # Publish the complete file without overwriting a take from another writer.
            os.link(temporary, path)
            return ToolResult(success=True, artifacts=[str(path)], model=payload["model_id"], cost_usd=None,
                              data={"output_path": str(path), "task_id": request_id, "billed_characters": characters,
                                    "estimated_cost_usd": estimate, "cost_status": "estimated"})
        except (ValueError, OSError, RuntimeError) as exc:
            return ToolResult(success=False, error=redact(str(exc), key), cost_usd=None)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
