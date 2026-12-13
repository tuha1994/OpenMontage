"""Submit and recover one Canvas operation using an injectable argument-vector runner."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5


class Canvas:
    def __init__(self, runner, inputs):
        self.runner = runner
        self.binary = os.getenv("DREAMINA_CLI_PATH", "dreamina-canvas")
        self.project = inputs.get("canvas_project_id")
        if not self.project:
            raise ValueError("Canvas requires canvas_project_id")

    def call(self, args, timeout=60):
        result = self.runner([self.binary, *args, "--project-id", self.project,
                              "--non-interactive", "--format", "json"],
                             capture_output=True, text=True, encoding="utf-8", timeout=timeout)
        if result.returncode:
            raise RuntimeError(f"Dreamina Canvas command failed (exit {result.returncode})")
        receipt = json.loads(result.stdout)
        if receipt.get("ok") is not True:
            raise RuntimeError("Dreamina Canvas did not confirm the operation")
        return receipt["data"]

    def register(self, role, value):
        if value.startswith(("node:", "res:", "vid:", "uri:")):
            return value
        media = "image" if role.endswith("frame") else role.removeprefix("reference_")
        if value.startswith("https://"):
            if media != "image":
                raise ValueError("Canvas remote URL imports require images")
            source = ["--source-url", value]
        elif Path(value).is_file():
            source = ["--file", value]
        else:
            raise ValueError("Canvas reference must be a file, image URL, or typed reference")
        resource = self.call(["resource", "upload", "--type", media, *source])
        return "res:" + resource["resourceId"]

    @staticmethod
    def validate(inputs):
        if not inputs.get("canvas_project_id"):
            raise ValueError("Canvas requires canvas_project_id")
        ceiling = inputs.get("credit_ceiling")
        if type(ceiling) is not int or ceiling < 0:
            raise ValueError("Canvas requires an approved integer credit_ceiling")
        if any(k in inputs for k in ("seed", "generate_audio", "return_last_frame")):
            raise ValueError("Requested generation option is unavailable in Canvas CLI")
        return ceiling

    def submit(self, model, inputs, refs):
        ceiling = self.validate(inputs)
        mode = "t2v" if not refs else "first_last_frame" if refs[0][0] == "first_frame" else "m2v"
        args = ["node", "create", "video", "--mode", mode, "--model", model, "--prompt", inputs["prompt"],
                "--duration", str(inputs["duration"]), "--ratio", inputs.get("aspect_ratio", "16:9"),
                "--resolution", inputs.get("resolution", "720p").upper(), "--run",
                "--credit-ceiling", str(ceiling)]
        if inputs.get("request_id"):
            args.extend(["--submit-id", str(uuid5(NAMESPACE_URL, self.project + "/" + inputs["request_id"]))])
        for role, value in refs:
            args.extend(["--ref", self.register(role, value)])
        return self.call(args)["submission"]["submitId"]

    def finish(self, task, output, timeout):
        wait = self.call(["operation", "wait", task, "--timeout", f"{timeout}s"], timeout + 10)
        if wait["state"].lower() not in ("success", "succeeded", "completed"):
            raise RuntimeError("Canvas operation did not complete")
        resource = wait["resources"][0]
        if resource["state"].lower() not in ("success", "succeeded", "completed"):
            raise RuntimeError("Canvas video resource did not complete")
        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as tmp:
            path = Path(tmp) / "video.mp4"
            self.call(["resource", "download", resource["resourceId"], "--output", str(path)], timeout)
            if not path.is_file() or not path.stat().st_size:
                raise RuntimeError("Canvas download produced no video")
            os.replace(path, output)
