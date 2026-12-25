from typing import Any

from support import sign_up


def test_defaults_are_returned_without_account_fields(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "defaults@example.com")
    response = client.get("/settings", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body == {"lang_ui": "en", "lang_voice": "en", "theme": "system", "daily_minutes": 120}
    assert "email" not in body
    assert "password_hash" not in body


def test_update_changes_only_given_fields(build_client) -> None:  # type: ignore[no-untyped-def]
    client, repo = build_client()
    headers = sign_up(client, "update@example.com")
    response = client.put("/settings", json={"lang_voice": "ta", "theme": "dark"}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["lang_voice"] == "ta"
    assert response.json()["theme"] == "dark"
    assert response.json()["lang_ui"] == "en"
    assert client.get("/settings", headers=headers).json()["lang_voice"] == "ta"
    user = repo.get_user_by_email("update@example.com")
    assert user is not None
    profile: dict[str, Any] = repo.get_item(user.user_id, "PROFILE") or {}
    assert profile["password_hash"] == user.password_hash
    assert profile["email"] == "update@example.com"


def test_unknown_language_and_theme_are_rejected(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "bad@example.com")
    assert client.put("/settings", json={"lang_ui": "fr"}, headers=headers).status_code == 422
    assert client.put("/settings", json={"theme": "neon"}, headers=headers).status_code == 422


def test_daily_minutes_range_is_checked(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "minutes@example.com")
    assert client.put("/settings", json={"daily_minutes": 0}, headers=headers).status_code == 422
    response = client.put("/settings", json={"daily_minutes": 90}, headers=headers)
    assert response.json()["daily_minutes"] == 90


def test_unknown_fields_are_rejected(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    headers = sign_up(client, "extra@example.com")
    response = client.put("/settings", json={"password_hash": "x"}, headers=headers)
    assert response.status_code == 422


def test_settings_need_a_signed_in_user(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    assert client.get("/settings").status_code == 401
    assert client.put("/settings", json={"theme": "dark"}).status_code == 401
