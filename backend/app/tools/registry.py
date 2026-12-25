from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.storage.base import Repository


@dataclass(frozen=True)
class ToolContext:
    """What a tool may touch: the signed-in user's records and the user's output folder."""

    user_id: str
    repo: Repository
    output_root: Path


@dataclass(frozen=True)
class ToolResult:
    """Output of a tool after its own verification passed. A failed check raises ToolError
    instead, so a ToolResult always means the work was checked."""

    output: dict[str, Any]


@dataclass(frozen=True)
class ToolSpec:
    """A tool the execution engine may run. The model names a tool and gives arguments. The
    engine validates both against this spec and never runs model text as code."""

    name: str
    description: str
    args_model: type[BaseModel]
    requires_approval: bool
    run: Callable[[Any, ToolContext], ToolResult]
