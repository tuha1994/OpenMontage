"""Dreamina Canvas CLI video adapter with credit approval and safe resume."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool, Determinism, ResourceProfile, ResumeSupport, RetryPolicy,
    ToolResult, ToolRuntime, ToolStability, ToolStatus, ToolTier,
)
from tools.provider_jobs import save_job
from tools.provider_pricing import PriceQuoteRequired


_CROCKFORD = "0123456789abcdefghjkmnpqrstvwxyz"
_MODELS = [
    "seedance_2.0", "seedance_2.0_fast", "seedance_2.0_mini",
    "seedance_2.5", "seedance_2.5_draft", "seedance_2.5_flash",
]


class DreaminaCLIVideo(BaseTool):
    name = "dreamina_cli_video"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    stability = ToolStability.EXPERIMENTAL
    determinism = Determinism.STOCHASTIC
    runtime = ToolRuntime.API
    capability = "video_generation"
    provider = "dreamina"
    capabilities = ["text_to_video", "image_to_video"]
    supports = {
        "text_to_video": True, "image_to_video": True,
        "multi_reference_video": False, "audio_reference": False,
        "video_reference": False,
    }
    best_for = ["Dreamina Canvas video generation with account credits"]
    not_good_for = ["multiple image references or audio/video references (CLI m2v is not wired into this adapter)"]
    dependencies = ["cmd:dreamina-canvas"]
    install_instructions = "Install the official Dreamina Canvas CLI and sign in."
    agent_skills = ["dreamina-canvas-cli"]
    resource_profile = ResourceProfile(network_required=True)
    retry_policy = RetryPolicy(max_retries=0)
    resume_support = ResumeSupport.FROM_CHECKPOINT
    side_effects = ["uploads an optional image", "saves a video draft", "submits a credit-billed generation", "downloads a video"]
    user_visible_verification = ["Play the downloaded video"]

    input_schema = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string"},
            "model": {"type": "string", "enum": _MODELS},
            "operation": {"type": "string", "enum": ["text_to_video", "image_to_video"]},
            "project_id": {"type": "string"},
            "reference_image_path": {"type": "string"},
            "ratio": {"type": "string"},
            "aspect_ratio": {"type": "string"},
            "resolution": {"type": "string"},
            "duration": {"type": ["number", "string"]},
            "output_path": {"type": "string"},
            "job_path": {"type": "string"},
            "resume_job": {"type": "object"},
            "approved_credits": {"type": "integer", "minimum": 0},
            "poll_timeout": {"type": "integer", "minimum": 0},
        },
    }

    @staticmethod
    def _binary() -> str | None:
        found = shutil.which("dreamina-canvas")
        if found:
            return found
        if os.name == "nt":
            fallback = Path.home() / "bin" / "dreamina-canvas.exe"
            if fallback.is_file():
                return str(fallback)
        return None

    @classmethod
    def _call(cls, *args: str, timeout: int = 90) -> dict[str, Any]:
        binary = cls._binary()
        if not binary:
            raise RuntimeError(cls.install_instructions)
        try:
            proc = subprocess.run(
                [binary, *args, "--non-interactive", "--format", "json"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Dreamina CLI timed out; resume with saved identifiers") from exc
        if proc.returncode == 20 and args[:2] == ("operation", "wait"):
            raise RuntimeError("Dreamina wait ended before completion; resume with the saved submit ID")
        lines = [line for line in (proc.stdout or "").splitlines() if line.strip().startswith("{")]
        if not lines:
            raise RuntimeError(f"Dreamina CLI exited {proc.returncode} without JSON")
        body = json.loads(lines[-1])
        if proc.returncode or not body.get("ok"):
            error = body.get("error") or {}
            raise RuntimeError(f"Dreamina CLI error {error.get('code', proc.returncode)}: {error.get('message', 'unknown error')}")
        return body.get("data") or {}

    def get_status(self) -> ToolStatus:
        if not self._binary():
            return ToolStatus.UNAVAILABLE
        try:
            return ToolStatus.AVAILABLE if self._call("auth", "status").get("loggedIn") is True else ToolStatus.UNAVAILABLE
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
            return ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        raise PriceQuoteRequired("Dreamina prices the saved video draft in account credits")

    def dry_run(self, inputs: dict[str, Any]) -> dict[str, Any]:
        return {**super().dry_run(inputs), "would_execute": False,
                "quote_reason": "Call execute without approved_credits to save and quote a draft; no generation is submitted"}

    @staticmethod
    def _checkpoint_path(inputs: dict[str, Any]) -> str:
        return str(inputs.get("job_path") or Path(inputs.get("output_path") or "dreamina_video.mp4").with_suffix(".dreamina-job.json"))

    @staticmethod
    def _new_job(inputs: dict[str, Any]) -> dict[str, Any]:
        required = ["prompt", "model", "project_id", "output_path", "resolution", "duration"]
        missing = [key for key in required if not inputs.get(key)]
        if not (inputs.get("ratio") or inputs.get("aspect_ratio")):
            missing.append("ratio or aspect_ratio")
        if missing:
            raise ValueError(f"Dreamina requires {', '.join(missing)}")
        if inputs["model"] not in _MODELS:
            raise ValueError("Model is not in the verified Dreamina Canvas video catalog")
        operation = inputs.get("operation") or ("image_to_video" if inputs.get("reference_image_path") else "text_to_video")
        if operation not in {"text_to_video", "image_to_video"}:
            raise ValueError("Unsupported Dreamina video operation")
        if (operation == "image_to_video") != bool(inputs.get("reference_image_path")):
            raise ValueError("image_to_video requires reference_image_path; text_to_video does not accept it")
        if float(inputs["duration"]) <= 0:
            raise ValueError("duration must be positive")
        if inputs.get("ratio") and inputs.get("aspect_ratio") and inputs["aspect_ratio"] != inputs["ratio"]:
            raise ValueError("ratio and aspect_ratio disagree")
        try:
            uuid.UUID(str(inputs["project_id"]))
        except (ValueError, TypeError) as exc:
            raise ValueError("project_id must be a UUID") from exc
        return {
            "provider": "dreamina", "phase": "new", "project_id": inputs["project_id"],
            "node_id": "node_" + "".join(secrets.choice(_CROCKFORD) for _ in range(10)),
            "update_id": str(uuid.uuid4()), "submit_id": str(uuid.uuid4()),
            "operation": operation, "model": inputs["model"],
            "output_path": inputs["output_path"],
        }

    def _save(self, path: str, job: dict[str, Any], phase: str) -> None:
        job["phase"] = phase
        save_job(path, job)

    def _quote_result(self, job: dict[str, Any], available: Any, items: list[Any]) -> ToolResult:
        return ToolResult(
            success=False, error="Dreamina credit approval required before video submission",
            data={"approval_required": True,
                  "approval": {"credits": job["quote_credits"], "unit": "Dreamina credits",
                               "suggested_ceiling": job["quote_credits"],
                               "items": items, "node_id": job["node_id"]},
                  "available_credits": available, "resume_job": job}, cost_usd=0.0,
        )

    @staticmethod
    def _reject_unsupported_references(inputs: dict[str, Any]) -> None:
        aliases = {
            "image_path", "image_paths", "image_url", "image_urls",
            "video_path", "video_paths", "video_url", "video_urls",
            "audio_path", "audio_paths", "audio_url", "audio_urls",
            "references", "refs",
        }
        supplied = [
            key for key, value in inputs.items()
            if value and ((key.startswith("reference_") and key != "reference_image_path")
                          or key in aliases)
        ]
        if supplied:
            raise ValueError(
                "Dreamina adapter accepts one local reference_image_path only; "
                f"CLI m2v references are not implemented ({', '.join(supplied)})"
            )

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        checkpoint = self._checkpoint_path(inputs)
        job = dict(inputs.get("resume_job") or {})
        if not job and Path(checkpoint).is_file():
            try:
                job = json.loads(Path(checkpoint).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return ToolResult(success=False, error="Unreadable Dreamina checkpoint; do not start a new task")
        previously_quoted = job.get("phase") == "quoted" and isinstance(job.get("quote_credits"), int)
        try:
            self._reject_unsupported_references(inputs)
            if self.get_status() != ToolStatus.AVAILABLE:
                raise RuntimeError(self.install_instructions)
            if not job:
                job = self._new_job(inputs)
                self._save(checkpoint, job, "new")
            if job.get("provider") != "dreamina" or not all(job.get(k) for k in ("project_id", "node_id", "submit_id", "output_path")):
                raise ValueError("Invalid Dreamina resume job")
            if inputs.get("project_id") and inputs["project_id"] != job["project_id"]:
                raise ValueError("Dreamina resume project mismatch")
            if inputs.get("output_path") and inputs["output_path"] != job["output_path"]:
                raise ValueError("Dreamina resume output mismatch")
            project = job["project_id"]
            node = job["node_id"]
            if job["phase"] == "completed" and Path(job["output_path"]).is_file():
                return ToolResult(success=True, data={"provider": "dreamina", "output": job["output_path"],
                                                      "resume_job": job, "cost_status": "credits"},
                                  artifacts=[job["output_path"]], cost_usd=None, model=job["model"])
            if job["phase"] == "new" and job["operation"] == "image_to_video":
                image = Path(inputs.get("reference_image_path") or "")
                if not image.is_file():
                    raise ValueError("Reference image does not exist")
                self._call("resource", "upload", "--dry-run", "--project-id", project,
                           "--file", str(image), "--type", "image")
                job["resource_id"] = str(uuid.uuid4())
                self._save(checkpoint, job, "uploading")
                uploaded = self._call("resource", "upload", "--project-id", project,
                                      "--file", str(image), "--type", "image", "--resource-id", job["resource_id"])
                if uploaded.get("resourceId") != job["resource_id"]:
                    raise RuntimeError("Dreamina upload returned a different resource ID")
                self._save(checkpoint, job, "uploaded")
            if job["phase"] == "uploading":
                observed = self._call("resource", "get", "--resource-id", job["resource_id"], "--project-id", project)
                if observed.get("status") != "success":
                    raise RuntimeError("Reference upload outcome is uncertain; inspect resource before retrying")
                self._save(checkpoint, job, "uploaded")
            if job["phase"] in {"new", "uploaded"}:
                required = ("prompt", "resolution", "duration")
                if any(not inputs.get(key) for key in required) or not (inputs.get("ratio") or inputs.get("aspect_ratio")):
                    raise ValueError("Original prompt, ratio, resolution and duration are needed to resume draft creation")
                if inputs.get("model") and inputs["model"] != job["model"]:
                    raise ValueError("Dreamina resume model mismatch")
                ratio = inputs.get("ratio") or inputs["aspect_ratio"]
                words = ["node", "create", "video", "--project-id", project, "--node-id", node,
                         "--update-id", job["update_id"], "--mode",
                         "first_last_frame" if job["operation"] == "image_to_video" else "t2v",
                         "--model", job["model"], "--prompt", inputs["prompt"], "--ratio", ratio,
                         "--resolution", inputs["resolution"], "--duration", str(inputs["duration"]), "--count", "1"]
                if job["operation"] == "image_to_video":
                    words.extend(["--ref", "res:" + job["resource_id"]])
                self._call(*words, "--dry-run")
                self._save(checkpoint, job, "creating")
                saved = self._call(*words)
                if (saved.get("node") or {}).get("nodeId") != node:
                    raise RuntimeError("Dreamina draft returned a different node ID")
                self._save(checkpoint, job, "draft_saved")
            if job["phase"] == "creating":
                observed = self._call("node", "show", "--project-id", project, "--node-id", node)
                if not any(item.get("nodeId") == node and item.get("node") for item in observed.get("nodes", [])):
                    raise RuntimeError("Draft save outcome is uncertain; do not create another node")
                self._save(checkpoint, job, "draft_saved")
            if job["phase"] in {"draft_saved", "quoted"}:
                quote = self._call("node", "quote", "--project-id", project, "--node-id", node)
                credits = quote.get("totalMaxCredits")
                if not isinstance(credits, int) or credits < 0 or quote.get("confirmable") is False:
                    raise RuntimeError("Dreamina did not return a confirmable credit quote")
                job["quote_credits"] = credits
                self._save(checkpoint, job, "quoted")
                account = self._call("auth", "account")
                available = account.get("availableCredits")
                if isinstance(available, str) and available.isdecimal():
                    available = int(available)
                approved = inputs.get("approved_credits")
                if not previously_quoted or approved is None or not isinstance(approved, int) or isinstance(approved, bool) or approved < credits:
                    return self._quote_result(job, available, quote.get("items") or [])
                if not isinstance(available, (int, float)) or isinstance(available, bool):
                    raise RuntimeError("Current Dreamina credit balance is unknown; do not submit")
                if available < credits:
                    raise RuntimeError("Dreamina account has insufficient credits")
                confirmed = self._call("node", "confirm", "--project-id", project,
                                       "--node-id", node, "--credit-ceiling", str(approved))
                token = confirmed.get("creditConfirmationToken")
                if not token:
                    raise RuntimeError("Dreamina did not return a credit confirmation token")
                self._save(checkpoint, job, "submitting")
                submitted = self._call("node", "run", "--project-id", project,
                                       "--node-id", node, "--submit-id", job["submit_id"],
                                       "--credit-token", token)
                item = (submitted.get("items") or [{}])[0]
                if item.get("submitId") != job["submit_id"]:
                    raise RuntimeError("Dreamina run did not confirm the original submit ID")
                self._save(checkpoint, job, "submitted")
            if job["phase"] == "submitting":
                observed = self._call("operation", "status", job["submit_id"], "--project-id", project)
                if observed.get("submissionOutcome") not in {"accepted", "in_progress", "completed"} and observed.get("state") not in {"pending", "running", "succeeded"}:
                    raise RuntimeError("Dreamina submission outcome is uncertain; do not resubmit")
                self._save(checkpoint, job, "submitted")
            if job["phase"] == "submitted":
                wait_seconds = int(inputs.get("poll_timeout", 600))
                waited = self._call("operation", "wait", job["submit_id"], "--project-id", project,
                                    "--timeout", f"{wait_seconds}s", timeout=wait_seconds + 90)
                resources = waited.get("resources") or []
                if waited.get("state") not in {"success", "succeeded"} or not resources:
                    raise RuntimeError("Dreamina task is incomplete or failed; resume with the saved submit ID")
                successful = [item for item in resources if item.get("state") in {"success", "succeeded"} and item.get("resourceId")]
                if not successful:
                    raise RuntimeError("Dreamina task has no successful video resource")
                job["resource_id"] = successful[0]["resourceId"]
                self._save(checkpoint, job, "downloading")
            if job["phase"] == "downloading":
                output = Path(job["output_path"])
                output.parent.mkdir(parents=True, exist_ok=True)
                got = self._call("resource", "download", job["resource_id"], "--project-id", project,
                                 "--output", str(output))
                if not got.get("path") or Path(got["path"]).resolve() != output.resolve() or not output.is_file() or output.stat().st_size == 0:
                    raise RuntimeError("Dreamina download did not produce the requested video file")
                self._save(checkpoint, job, "completed")
                return ToolResult(success=True,
                                  data={"provider": "dreamina", "model": job["model"],
                                        "output": str(output), "resume_job": job,
                                        "credits_approved": job["quote_credits"], "cost_status": "credits"},
                                  artifacts=[str(output)], model=job["model"], cost_usd=None)
            raise RuntimeError(f"Dreamina job cannot resume from phase {job['phase']}")
        except Exception as exc:
            return ToolResult(success=False, error=f"Dreamina CLI video failed: {exc}",
                              data={"resume_job": job} if job else {},
                              cost_usd=None if job.get("phase") in {"submitting", "submitted", "downloading", "completed"} else 0.0)
