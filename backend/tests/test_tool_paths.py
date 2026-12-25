"""Path safety for tool outputs (task 4.7, R12.5). Inputs with `../`, separators, drive
letters and absolute paths must be refused, and generated names must stay in the folder."""

from pathlib import Path
from uuid import uuid4

import pytest

from app.errors import ToolError
from app.tools.paths import FILE_NAME_PATTERN, new_file_name, output_file_path, user_output_dir


@pytest.mark.parametrize(
    "file_name",
    [
        "../evil.ics",
        "..\\evil.ics",
        "../../evil.md",
        "/etc/passwd",
        "/abs/evil.md",
        "\\abs\\evil.md",
        "C:\\Windows\\evil.md",
        "C:evil.md",
        "sub/dir.md",
        "sub\\dir.md",
        "a/../b.md",
        ".hidden.md",
        "evil.exe",
        "",
        "Upper.md",
    ],
)
def test_output_file_path_refuses_unsafe_names(tmp_path: Path, file_name: str) -> None:
    with pytest.raises(ToolError):
        output_file_path(tmp_path / "user", file_name)


@pytest.mark.parametrize("user_id", ["../other", "/abs", "", "ABCDEF" * 5 + "AB", "a" * 31])
def test_user_output_dir_refuses_unsafe_user_ids(tmp_path: Path, user_id: str) -> None:
    with pytest.raises(ToolError):
        user_output_dir(tmp_path, user_id)


def test_user_output_dir_accepts_generated_user_ids(tmp_path: Path) -> None:
    user_id = uuid4().hex

    assert user_output_dir(tmp_path, user_id) == tmp_path / user_id


def test_output_file_path_accepts_a_generated_name(tmp_path: Path) -> None:
    user_dir = user_output_dir(tmp_path, uuid4().hex)
    name = new_file_name("Study plan", "md")

    path = output_file_path(user_dir, name)

    assert path.parent == user_dir.resolve()
    assert path.name == name


@pytest.mark.parametrize(
    "title",
    ["../../../etc/passwd", "..\\..\\windows\\system32", "/etc/shadow", "C:\\secret", "   ", "अध्ययन"],
)
def test_generated_names_from_hostile_titles_stay_in_the_user_folder(
    tmp_path: Path,
    title: str,
) -> None:
    user_dir = user_output_dir(tmp_path, uuid4().hex)
    name = new_file_name(title, "ics")

    path = output_file_path(user_dir, name)

    assert path.parent == user_dir.resolve()
    assert FILE_NAME_PATTERN.fullmatch(name)


def test_new_file_name_keeps_only_ascii_letters_digits_and_hyphens() -> None:
    name = new_file_name("Prepare for AWS exam!!", "md")

    stem, _, extension = name.rpartition(".")
    assert extension == "md"
    assert stem.startswith("prepare-for-aws-exam-")
    assert all(char.islower() or char.isdigit() or char == "-" for char in stem)
