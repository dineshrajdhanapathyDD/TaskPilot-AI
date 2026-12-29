"""Path safety for tool outputs (R12.5).

Every output lives at `<output_root>/<user_id>/<file_name>`. The user ID and the file name
must match a strict whitelist, and the resolved path must stay inside the user's folder.
Model text never becomes a path: file names come from `new_file_name`, which keeps only
lowercase letters, digits and hyphens from the title.
"""

import re
from pathlib import Path
from uuid import uuid4

from app.errors import ToolError

HEX_ID_PATTERN = re.compile(r"[a-f0-9]{32}")
USER_OUTPUT_ID_PATTERN = re.compile(
    r"(?:[a-f0-9]{32}|demo-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-"
    r"[89ab][0-9a-f]{3}-[0-9a-f]{12})"
)
FILE_NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{0,99}\.(ics|md)")
SLUG_MAX_LENGTH = 60
UNSAFE_PATH_MESSAGE = "The output path is not allowed."


def user_output_dir(output_root: Path, user_id: str) -> Path:
    if not USER_OUTPUT_ID_PATTERN.fullmatch(user_id):
        raise ToolError(UNSAFE_PATH_MESSAGE)
    return output_root / user_id


def output_file_path(user_dir: Path, file_name: str) -> Path:
    """Return the path for `file_name` inside `user_dir`. Rejects separators, `..`, drive
    letters and absolute paths before the path is resolved."""
    if not FILE_NAME_PATTERN.fullmatch(file_name):
        raise ToolError(UNSAFE_PATH_MESSAGE)
    resolved_dir = user_dir.resolve()
    path = (resolved_dir / file_name).resolve()
    if path.parent != resolved_dir:
        raise ToolError(UNSAFE_PATH_MESSAGE)
    return path


def new_file_name(title: str, extension: str) -> str:
    """Build a file name from the title's ASCII letters and digits, plus a random suffix."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:SLUG_MAX_LENGTH].strip("-")
    return f"{slug or 'file'}-{uuid4().hex[:8]}.{extension}"
