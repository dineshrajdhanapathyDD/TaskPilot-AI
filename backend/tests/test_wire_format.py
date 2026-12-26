"""Wire-level check for transactions. Stubber validates requests before boto3 transforms them, so it
cannot see the double serialization this test guards against. A before-send hook records the request
body that would be sent, then stops the call. Nothing leaves the process."""

import json

import boto3
import pytest

from app.storage.base import UserRecord, email_claim_item, user_profile_item
from app.storage.dynamodb import DynamoDBRepository

TABLE = "taskpilot-test"
KEY_ATTRIBUTES = ("PK", "SK")


class _StopBeforeSend(Exception):
    pass


def _session() -> boto3.session.Session:
    return boto3.session.Session(
        aws_access_key_id="placeholder", aws_secret_access_key="placeholder", region_name="ap-south-1"
    )


def _capturing_repo(captured: dict) -> DynamoDBRepository:
    session = _session()
    resource = session.resource("dynamodb")
    client = session.client("dynamodb")

    def capture(request, **kwargs):
        captured["body"] = request.body
        raise _StopBeforeSend()

    client.meta.events.register("before-send.dynamodb.TransactWriteItems", capture)
    return DynamoDBRepository(resource, TABLE, transact_client=client)


def _user() -> UserRecord:
    return UserRecord(
        user_id="u1",
        email="ana@example.com",
        password_hash="$2b$12$hash",
        created_at="2026-12-26T00:00:00+00:00",
    )


def _wire_put_items(captured: dict) -> list[dict]:
    body = captured["body"]
    body = json.loads(body) if isinstance(body, (bytes, str)) else body
    return [entry["Put"]["Item"] for entry in body["TransactItems"]]


def test_registration_transaction_sends_key_attributes_as_strings() -> None:
    captured: dict = {}
    repo = _capturing_repo(captured)
    with pytest.raises(_StopBeforeSend):
        repo.create_user(_user())

    claim, profile = _wire_put_items(captured)
    for item in (claim, profile):
        for name in KEY_ATTRIBUTES:
            assert list(item[name].keys()) == ["S"], f"{name} must be sent as a string, not {list(item[name].keys())}"
    assert set(claim) == set(email_claim_item(_user()))
    assert set(profile) == set(user_profile_item(_user()))


def test_transactions_do_not_use_the_resource_client() -> None:
    captured: dict = {}
    repo = _capturing_repo(captured)
    assert repo._transact_client is not repo._table.meta.client
    assert repo._transact_client.meta.service_model.service_name == "dynamodb"
