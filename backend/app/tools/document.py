"""Tool `generate_document`: writes a Markdown file and checks that it was written."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.errors import ToolError
from app.tools.paths import new_file_name, output_file_path, user_output_dir
from app.tools.registry import ToolContext, ToolResult, ToolSpec

MAX_TITLE_LENGTH = 200
MAX_HEADING_LENGTH = 200
MAX_SECTION_TEXT = 5000
MAX_SECTIONS = 20
VERIFY_FAILED_MESSAGE = "The document could not be verified."


def _single_line(value: str) -> str:
    # Headings and titles stay on one line so the Markdown structure is kept.
    return " ".join(value.split())


class DocumentSection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    heading: str = Field(min_length=1, max_length=MAX_HEADING_LENGTH)
    text: str = Field(default="", max_length=MAX_SECTION_TEXT)

    @field_validator("heading")
    @classmethod
    def _one_line_heading(cls, value: str) -> str:
        return _single_line(value)


class GenerateDocumentArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
    sections: list[DocumentSection] = Field(min_length=1, max_length=MAX_SECTIONS)

    @field_validator("title")
    @classmethod
    def _one_line_title(cls, value: str) -> str:
        return _single_line(value)


def build_markdown(title: str, sections: list[DocumentSection]) -> str:
    parts = [f"# {title}\n"]
    for section in sections:
        parts.append(f"\n## {section.heading}\n\n{section.text}\n")
    return "".join(parts)


def _run(args: GenerateDocumentArgs, ctx: ToolContext) -> ToolResult:
    text = build_markdown(args.title, args.sections)
    user_dir = user_output_dir(ctx.output_root, ctx.user_id)
    file_name = new_file_name(args.title, "md")
    path = output_file_path(user_dir, file_name)
    user_dir.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    written = path.read_bytes().decode("utf-8")
    if not written or not written.startswith(f"# {args.title}\n"):
        raise ToolError(VERIFY_FAILED_MESSAGE)
    return ToolResult(output={"file_name": file_name})


GENERATE_DOCUMENT = ToolSpec(
    name="generate_document",
    description="Write a Markdown document with a title and sections.",
    args_model=GenerateDocumentArgs,
    requires_approval=True,
    run=_run,
)
