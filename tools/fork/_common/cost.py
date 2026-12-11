"""Recover paid tasks without reserving or submitting twice for a take."""
import json
import math
import os
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from tools.cost_tracker import CostTracker
from tools.base_tool import ToolStatus
from lib.config_model import BudgetMode


class OutcomeUnknown(RuntimeError):
    """Submit may have reached the provider; look up its idempotency key before continuing."""


class AtomicCostTracker(CostTracker):
    """Keep the upstream cost log format and governance, publish each edit atomically."""
    def _save(self):
        path = self.cost_log_path
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
        try:
            self.cost_log_path = temporary
            super()._save()
            os.replace(temporary, path)
        finally:
            self.cost_log_path = path
            temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class Route:
    tool: str
    provider: str
    host: str
    backend: str
    model: str

    def __post_init__(self):
        if any(not isinstance(value, str) or not value.strip() for value in asdict(self).values()):
            raise ValueError("Every approved route field must be explicit")

    def pinned_inputs(self, inputs):
        return {**inputs, "preferred_tool": self.tool, "allowed_providers": [self.provider],
                "hosting_provider": self.host, "backend": self.backend, "model": self.model}


class FilmTasks:
    def __init__(self, progress, *, budget_usd, single_action_approval_usd=0.50):
        self.progress = progress
        self.policy = dict(budget_total_usd=budget_usd, mode=BudgetMode.CAP,
                           single_action_approval_usd=single_action_approval_usd,
                           cost_log_path=progress.directory / "cost_log.json")

    def submit(self, *, shot_id, take_id, route, selector, registry, inputs):
        """Called after user approves route. Adapter must implement submit-only and route readiness."""
        pinned = route.pinned_inputs(inputs)
        encoded = json.dumps(asdict(route), sort_keys=True)
        operation = json.dumps(pinned, sort_keys=True, allow_nan=False)
        # Store only a fingerprint; prompts and signed reference URLs don't belong in the ledger.
        fingerprint = sha256(operation.encode()).hexdigest()
        with self.progress.transaction() as db:
            shot = db.execute("SELECT revision FROM shots WHERE shot_id=?", (shot_id,)).fetchone()
            if not shot:
                raise ValueError("Unknown shot")
            old = db.execute("SELECT * FROM takes WHERE take_id=?", (take_id,)).fetchone()
            if old:
                if (old["shot_id"], old["revision"], old["route"], old["operation"]) != (
                        shot_id, shot["revision"], encoded, fingerprint):
                    raise ValueError("Take already used for different inputs")
                if old["task_id"]:
                    return old["task_id"]
                raise OutcomeUnknown("Look up the take request ID at the provider before retrying")
            tool = registry.get(route.tool)
            if (not tool or tool.provider != route.provider
                    or getattr(tool, "hosting_provider", tool.provider) != route.host
                    or tool.get_status() != ToolStatus.AVAILABLE
                    or not getattr(tool, "supports_submission", lambda *_: False)(route.backend, route.model)):
                raise ValueError("Approved tool/backend/model unavailable")
            estimate = tool.estimate_cost(pinned)
            if estimate is None or not math.isfinite(estimate) or estimate < 0:
                raise ValueError("Film submission requires a finite cost estimate")
            tracker = AtomicCostTracker(**self.policy)
            tracker.approve_tool(route.tool)
            label = f"film take {take_id}"
            # Recover the same entry after a process exits between the two local stores.
            entry = next((x for x in tracker.entries if x["operation"] == label), None)
            if entry and (entry["tool"] != route.tool or entry["estimated_usd"] != round(estimate, 4)):
                raise ValueError("Existing cost entry differs; reconcile before retry")
            entry_id = entry["id"] if entry else tracker.estimate(route.tool, label, estimate)
            if not entry or entry["status"] == "estimated":
                tracker.reserve(entry_id)
            elif entry["status"] != "reserved":
                raise ValueError("Cost entry already closed")
            db.execute("""INSERT INTO takes(take_id,shot_id,revision,route,operation,entry_id)
                       VALUES (?,?,?,?,?,?)""", (take_id, shot_id, shot["revision"], encoded,
                                                  fingerprint, entry_id))
        result = selector.execute({**pinned, "submit_only": True, "request_id": take_id})
        if not result.success or not result.data or not result.data.get("task_id"):
            raise OutcomeUnknown("No confirmed task ID; reconcile using the take request ID")
        task_id = result.data["task_id"]
        self.attach_task(take_id, task_id)
        return task_id

    def attach_task(self, take_id, task_id):
        """Bind a submit response or a task independently recovered by provider lookup."""
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Missing task ID")
        with self.progress.transaction() as db:
            changed = db.execute("""UPDATE takes SET task_id=? WHERE take_id=?
                                 AND (task_id IS NULL OR task_id=?)""", (task_id, take_id, task_id))
            if changed.rowcount != 1:
                raise ValueError("Unknown take or conflicting provider task ID")

    def finish(self, take_id, task_id, path, actual_usd):
        if not math.isfinite(actual_usd) or actual_usd < 0:
            raise ValueError("Invalid actual cost")
        source = (self.progress.directory / path).resolve()
        relative = source.relative_to(self.progress.directory.resolve()).as_posix()
        if not source.is_file():
            raise FileNotFoundError(source)
        with self.progress.transaction() as db:
            take = db.execute("SELECT * FROM takes WHERE take_id=? AND task_id=?",
                              (take_id, task_id)).fetchone()
            if not take or (take["path"] and take["path"] != relative):
                raise ValueError("Unknown task or conflicting output")
            tracker = AtomicCostTracker(**self.policy)
            entry = next(x for x in tracker.entries if x["id"] == take["entry_id"])
            if entry["status"] == "reserved":
                tracker.reconcile(entry["id"], actual_usd)
            elif entry["status"] != "completed" or entry["actual_usd"] != round(actual_usd, 4):
                raise ValueError("Conflicting cost reconciliation")
            db.execute("UPDATE takes SET path=?,cost=? WHERE take_id=?", (relative, actual_usd, take_id))
