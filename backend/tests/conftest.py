import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sarvamai import SarvamAI

# Tests run as APP_ENV=test so Settings does not require JWT_SECRET. Set before app imports.
os.environ["APP_ENV"] = "test"

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.ratelimit import reset_rate_limits  # noqa: E402
from app.sarvam.client import SarvamClient  # noqa: E402
from app.storage.base import Repository  # noqa: E402
from support import JWT_TEST_SECRET, SARVAM_TEST_KEY, load_reply  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_rate_limits() -> None:
    # Rate-limit counters are process-wide, so each test starts with empty counters.
    reset_rate_limits()


@pytest.fixture
def scripted_sarvam() -> Callable[..., tuple[SarvamClient, list[httpx.Request]]]:
    """Build a real SarvamClient whose HTTP layer returns the given responses in order.

    Each argument is a fixture name from tests/fixtures/sarvam, or a raw chat response dict.
    The last response repeats once the list runs out. Every HTTP request is recorded.
    """

    def build(*responses: str | dict[str, Any]) -> tuple[SarvamClient, list[httpx.Request]]:
        bodies = [load_reply(item) if isinstance(item, str) else item for item in responses]
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, json=bodies[min(len(seen), len(bodies)) - 1])

        http = httpx.Client(transport=httpx.MockTransport(handler))
        sdk = SarvamAI(api_subscription_key=SARVAM_TEST_KEY, httpx_client=http)
        return SarvamClient(SARVAM_TEST_KEY, sdk=sdk, sleep=lambda _: None), seen

    return build


@pytest.fixture
def build_client(tmp_path: Path) -> Callable[..., tuple[TestClient, Repository]]:
    """Build the app with in-memory storage. Tool outputs go to 	mp_path/outputs."""

    def build(sarvam: SarvamClient | None = None) -> tuple[TestClient, Repository]:
        settings = Settings(
            _env_file=None,
            app_env="test",
            jwt_secret=JWT_TEST_SECRET,
            output_dir=str(tmp_path / "outputs"),
        )
        app = create_app(settings, sarvam=sarvam)
        return TestClient(app, raise_server_exceptions=False), app.state.repository

    return build
