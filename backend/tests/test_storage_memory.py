import pytest

from app.errors import Conflict
from app.storage import MemoryRepository
from app.storage.base import UserRecord


def _user(user_id: str = "u1", email: str = "ana@example.com") -> UserRecord:
    return UserRecord(
        user_id=user_id,
        email=email,
        password_hash="$2b$12$hash",
        created_at="2025-12-25T00:00:00+00:00",
    )


def test_create_user_and_lookup_by_id_and_email() -> None:
    repo = MemoryRepository()
    repo.create_user(_user())
    assert repo.get_user_by_id("u1") == _user()
    assert repo.get_user_by_email("ana@example.com") == _user()


def test_unknown_user_returns_none() -> None:
    repo = MemoryRepository()
    assert repo.get_user_by_id("missing") is None
    assert repo.get_user_by_email("missing@example.com") is None


def test_duplicate_email_raises_conflict_and_keeps_first_user() -> None:
    repo = MemoryRepository()
    repo.create_user(_user("u1"))
    with pytest.raises(Conflict):
        repo.create_user(_user("u2"))
    assert repo.get_user_by_id("u2") is None
    assert repo.get_user_by_email("ana@example.com").user_id == "u1"  # type: ignore[union-attr]


def test_record_lookup_is_scoped_to_user() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "TASK#t1", {"title": "Write spec"})
    assert repo.get_item("u1", "TASK#t1") == {"title": "Write spec"}
    assert repo.get_item("u2", "TASK#t1") is None


def test_get_item_strips_key_attributes_and_returns_copies() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "TASK#t1", {"title": "A", "tags": ["x"]}, gsi1=("G", "2025-01-01"))
    item = repo.get_item("u1", "TASK#t1")
    assert item == {"title": "A", "tags": ["x"]}
    assert item is not None
    item["tags"].append("mutated")
    assert repo.get_item("u1", "TASK#t1") == {"title": "A", "tags": ["x"]}


def test_query_items_filters_by_prefix_and_sorts_by_sort_key() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "TASK#b", {"n": 2})
    repo.put_item("u1", "TASK#a", {"n": 1})
    repo.put_item("u1", "GOAL#g", {"n": 3})
    repo.put_item("u2", "TASK#z", {"n": 4})
    assert repo.query_items("u1", "TASK#") == [{"n": 1}, {"n": 2}]


def test_query_gsi1_returns_matching_records_sorted() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "TASK#b", {"n": 2}, gsi1=("USER#u1#STATUS#Pending", "2025-02-01"))
    repo.put_item("u1", "TASK#a", {"n": 1}, gsi1=("USER#u1#STATUS#Pending", "2025-01-01"))
    repo.put_item("u1", "TASK#c", {"n": 3}, gsi1=("USER#u1#STATUS#Done", "2025-01-01"))
    assert repo.query_gsi1("USER#u1#STATUS#Pending") == [{"n": 1}, {"n": 2}]


def test_put_item_replaces_existing_record() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "TASK#t1", {"title": "old", "extra": 1})
    repo.put_item("u1", "TASK#t1", {"title": "new"})
    assert repo.get_item("u1", "TASK#t1") == {"title": "new"}
