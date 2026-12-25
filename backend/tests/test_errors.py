from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.config import Settings
from app.errors import NotFound, SarvamError
from app.main import create_app


class Item(BaseModel):
    count: int


def _client() -> TestClient:
    app = create_app(Settings(_env_file=None, app_env="test"))

    @app.get("/_t/not-found")
    def raise_not_found() -> None:
        raise NotFound()

    @app.get("/_t/sarvam")
    def raise_sarvam() -> None:
        raise SarvamError()

    @app.post("/_t/item")
    def take_item(item: Item) -> dict[str, int]:
        return {"count": item.count}

    @app.get("/_t/boom")
    def boom() -> None:
        raise RuntimeError("internal detail that must not leak")

    return TestClient(app, raise_server_exceptions=False)


def test_domain_error_has_one_shape_and_request_id() -> None:
    client = _client()
    response = client.get("/_t/not-found")
    assert response.status_code == 404
    body = response.json()
    assert body == {
        "error": {
            "code": "not_found",
            "message": "Not found.",
            "request_id": response.headers["X-Request-ID"],
        }
    }


def test_sarvam_error_maps_to_502() -> None:
    response = _client().get("/_t/sarvam")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "sarvam_error"


def test_validation_error_does_not_echo_input() -> None:
    response = _client().post("/_t/item", json={"count": "not-a-number-secret-marker"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "secret-marker" not in response.text


def test_unknown_route_uses_not_found_code() -> None:
    response = _client().get("/_t/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_unhandled_error_hides_details() -> None:
    response = _client().get("/_t/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "must not leak" not in response.text


def test_incoming_request_id_is_echoed() -> None:
    response = _client().get("/_t/not-found", headers={"X-Request-ID": "abcdef123456"})
    assert response.headers["X-Request-ID"] == "abcdef123456"
    assert response.json()["error"]["request_id"] == "abcdef123456"


def test_invalid_incoming_request_id_is_replaced() -> None:
    response = _client().get("/_t/not-found", headers={"X-Request-ID": "bad id!"})
    assert response.headers["X-Request-ID"] != "bad id!"
    assert len(response.headers["X-Request-ID"]) == 32
