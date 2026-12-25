"""Tool registry. The model names a tool and gives arguments. Only tools listed in REGISTRY
can run, and their arguments are validated against the tool's Pydantic model first."""

from typing import Any

from pydantic import BaseModel, ValidationError

from app.errors import ToolError
from app.tools.calendar_event import CALENDAR_EVENT
from app.tools.document import GENERATE_DOCUMENT
from app.tools.draft import DRAFT_MESSAGE
from app.tools.organize import ORGANIZE_TASK_LIST
from app.tools.registry import ToolSpec

REGISTRY: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (CALENDAR_EVENT, GENERATE_DOCUMENT, ORGANIZE_TASK_LIST, DRAFT_MESSAGE)
}
UNKNOWN_TOOL_MESSAGE = "The proposed tool is not available."
INVALID_ARGS_MESSAGE = "The proposed arguments are not valid for this tool."


def parse_tool_args(name: str, raw_args: dict[str, Any]) -> tuple[ToolSpec, BaseModel]:
    """Look up a tool and validate its arguments. Raises ToolError with a fixed message, so
    model output never appears in errors."""
    spec = REGISTRY.get(name)
    if spec is None:
        raise ToolError(UNKNOWN_TOOL_MESSAGE)
    try:
        parsed = spec.args_model.model_validate(raw_args)
    except ValidationError:
        raise ToolError(INVALID_ARGS_MESSAGE) from None
    return spec, parsed
