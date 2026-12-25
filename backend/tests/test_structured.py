import pytest

from app.agents.structured import extract_json_object


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ('{"a": 1}', '{"a": 1}'),
        ('```json\n{"a": 1}\n```', '{"a": 1}'),
        ('Here you go: {"a": {"b": 2}} Thanks.', '{"a": {"b": 2}}'),
        ("no json here", "no json here"),
    ],
)
def test_extract_json_object_drops_fences_and_prose(reply: str, expected: str) -> None:
    assert extract_json_object(reply) == expected
