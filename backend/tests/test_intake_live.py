import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import ENV_FILES, Settings
from app.main import create_app
from support import JWT_TEST_SECRET, sign_up

pytestmark = pytest.mark.live

DEMO_TEXT = (
    "I have three things to finish today: prepare for my AWS exam, write my project "
    "documentation and organize my study schedule."
)


def test_live_intake_demo_sentence_extracts_tasks() -> None:
    settings = Settings(_env_file=ENV_FILES, app_env="test", jwt_secret=JWT_TEST_SECRET)
    if not settings.sarvam_api_key.get_secret_value():
        pytest.skip("SARVAM_API_KEY is not set")
    client = TestClient(create_app(settings), raise_server_exceptions=False)
    headers = sign_up(client, f"live-{uuid4().hex[:8]}@example.com")

    response = client.post("/intake/text", json={"text": DEMO_TEXT}, headers=headers)

    assert response.status_code == 200, response.text
    tasks = response.json()["tasks"]
    # Printed for the phase review. Titles only, no keys or raw replies.
    print(json.dumps([task["title"] for task in tasks], ensure_ascii=False))
    assert 3 <= len(tasks) <= 20
