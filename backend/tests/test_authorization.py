from typing import Annotated

from fastapi import Depends
from fastapi.testclient import TestClient

from app.api.deps import CurrentUser, current_user, get_repository, owned_item
from app.config import Settings
from app.main import create_app
from app.storage.base import Repository

JWT_SECRET = "test-only-jwt-secret-" + "x" * 20
PASSWORD = "correct-horse-1"


def _client() -> tuple[TestClient, Repository]:
    app = create_app(Settings(_env_file=None, app_env="test", jwt_secret=JWT_SECRET))

    # Stand-in for a record route. Real record routes arrive in later phases and use the same
    # owned_item lookup.
    @app.get("/_t/tasks/{task_id}")
    def get_task(
        task_id: str,
        user: Annotated[CurrentUser, Depends(current_user)],
        repo: Annotated[Repository, Depends(get_repository)],
    ) -> dict[str, object]:
        return owned_item(repo, user, f"TASK#{task_id}")

    return TestClient(app, raise_server_exceptions=False), app.state.repository


def _sign_up(client: TestClient, email: str) -> dict[str, str]:
    token = client.post("/auth/register", json={"email": email, "password": PASSWORD}).json()[
        "access_token"
    ]
    return {"Authorization": f"Bearer {token}"}


def _error_fields(response_json: dict[str, dict[str, str]]) -> tuple[str, str]:
    error = response_json["error"]
    return error["code"], error["message"]


def test_user_cannot_read_another_users_record() -> None:
    client, repo = _client()
    alice = _sign_up(client, "alice@example.com")
    bob = _sign_up(client, "bob@example.com")
    bob_id = repo.get_user_by_email("bob@example.com").user_id  # type: ignore[union-attr]
    repo.put_item(bob_id, "TASK#t1", {"title": "Bob's private plan"})

    foreign = client.get("/_t/tasks/t1", headers=alice)
    assert foreign.status_code == 404
    assert "Bob's private plan" not in foreign.text

    assert client.get("/_t/tasks/t1", headers=bob).json() == {"title": "Bob's private plan"}


def test_foreign_and_missing_records_look_the_same() -> None:
    client, repo = _client()
    alice = _sign_up(client, "alice@example.com")
    bob = _sign_up(client, "bob@example.com")
    bob_id = repo.get_user_by_email("bob@example.com").user_id  # type: ignore[union-attr]
    repo.put_item(bob_id, "TASK#t1", {"title": "Bob's plan"})

    foreign = client.get("/_t/tasks/t1", headers=alice)
    missing = client.get("/_t/tasks/no-such-task", headers=bob)
    assert foreign.status_code == missing.status_code == 404
    assert _error_fields(foreign.json()) == _error_fields(missing.json()) == (
        "not_found",
        "Not found.",
    )


def test_user_sees_only_own_records_in_queries() -> None:
    _, repo = _client()
    repo.put_item("alice-id", "TASK#a", {"title": "Alice"})
    repo.put_item("bob-id", "TASK#b", {"title": "Bob"})
    assert repo.query_items("alice-id", "TASK#") == [{"title": "Alice"}]
