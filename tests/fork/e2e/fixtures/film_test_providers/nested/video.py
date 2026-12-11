from tools.base_tool import BaseTool, ToolResult, ToolStatus


class FixtureVideo(BaseTool):
    name = "fixture_video"
    provider = "fixture"
    hosting_provider = "fixture_host"
    capability = "video_generation"
    supports = {"text_to_video": True}
    input_schema = {"properties": {"model": {"enum": ["fixture"]}, "prompt": {}}}

    def __init__(self):
        self.calls = []

    def supports_submission(self, backend, model):
        return (backend, model) == ("local", "fixture")

    def get_status(self):
        return ToolStatus.AVAILABLE

    def estimate_cost(self, inputs):
        return 0.02

    def execute(self, inputs):
        assert self.supports_submission(inputs["backend"], inputs["model"])
        assert inputs["submit_only"] is True
        self.calls.append(inputs["request_id"])
        return ToolResult(success=True, data={"task_id": "task-" + inputs["request_id"]})


class OtherVideo(FixtureVideo):
    name = "other_fixture_video"
