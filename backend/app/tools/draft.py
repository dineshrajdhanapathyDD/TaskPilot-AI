"""Tool `draft_message`: stores a message draft for the user. Nothing is sent.

No approval is needed because the draft stays inside TaskPilot. The user copies it
elsewhere by hand.
"""

from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.errors import ToolError
from app.tools.registry import ToolContext, ToolResult, ToolSpec

VERIFY_FAILED_MESSAGE = "The draft could not be verified."


class DraftMessageArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    recipient_label: str = Field(min_length=1, max_length=100)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


def _run(args: DraftMessageArgs, ctx: ToolContext) -> ToolResult:
    draft_id = uuid4().hex
    attrs = {
        "recipient_label": args.recipient_label,
        "subject": args.subject,
        "body": args.body,
        "status": "Draft",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    ctx.repo.put_item(ctx.user_id, f"DRAFT#{draft_id}", attrs)
    stored = ctx.repo.get_item(ctx.user_id, f"DRAFT#{draft_id}")
    if stored is None or stored.get("body") != args.body or stored.get("subject") != args.subject:
        raise ToolError(VERIFY_FAILED_MESSAGE)
    return ToolResult(output={"draft_id": draft_id})


DRAFT_MESSAGE = ToolSpec(
    name="draft_message",
    description="Store a message draft for the user. Never sends it.",
    args_model=DraftMessageArgs,
    requires_approval=False,
    run=_run,
)
