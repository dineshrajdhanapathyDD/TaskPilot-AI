from fastapi.testclient import TestClient


def _preflight(client: TestClient, origin: str):  # type: ignore[no-untyped-def]
    return client.options(
        "/tasks",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )


def test_configured_frontend_origin_is_allowed(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    response = _preflight(client, "http://localhost:5173")
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_other_origins_are_not_allowed(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    response = _preflight(client, "https://evil.example")
    assert "access-control-allow-origin" not in response.headers


def test_request_id_header_is_exposed_to_the_frontend(build_client) -> None:  # type: ignore[no-untyped-def]
    client, _ = build_client()
    response = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert "X-Request-ID" in response.headers.get("access-control-expose-headers", "")
