"""Fountain import tool for the screenplay director."""
from tools.base_tool import BaseTool, ToolResult

from .fountain_parser import changed_dialogue_ids, changed_scene_ids, parse_fountain


class FountainToScreenplay(BaseTool):
    name = "fountain_to_screenplay"
    provider = "local"
    capability = "screenplay"
    capabilities = ["fountain_import"]
    description = "Import numbered Fountain scenes, validate production cues and compare revisions."
    input_schema = {"type": "object", "required": ["fountain"], "properties": {
        "fountain": {"type": "string"}, "previous_fountain": {"type": "string"}}}

    def execute(self, inputs):
        try:
            screenplay = parse_fountain(inputs.get("fountain"))
            previous = (parse_fountain(inputs["previous_fountain"])
                        if "previous_fountain" in inputs else {"scenes": []})
            return ToolResult(success=True, data={"film_screenplay": screenplay,
                              "changed_scene_ids": changed_scene_ids(previous, screenplay),
                              "changed_dialogue_ids": changed_dialogue_ids(previous, screenplay)})
        except ValueError as error:
            return ToolResult(success=False, error=str(error))
