"""DynamoDB repository tests against botocore's Stubber.

The Stubber validates each call against the real DynamoDB API model and returns canned
responses, so no request leaves the process. The credentials below are placeholders.
"""

from decimal import Decimal

import boto3
import pytest
from botocore.stub import Stubber

from app.errors import Conflict
from app.storage.base import UserRecord
from app.storage.dynamodb import DynamoDBRepository

TABLE = "taskpilot-test"


@pytest.fixture
def stubbed() -> tuple[DynamoDBRepository, Stubber]:
    session = boto3.session.Session(
        aws_access_key_id="placeholder",
        aws_secret_access_key="placeholder",
        region_name="us-east-1",
    )
    resource = session.resource("dynamodb")
    stubber = Stubber(resource.meta.client)
    stubber.activate()
    return DynamoDBRepository(resource, TABLE), stubber


def _user() -> UserRecord:
    return UserRecord(
        user_id="u1",
        email="ana@example.com",
        password_hash="$2b$12$hash",
        created_at="2025-12-25T00:00:00+00:00",
    )


def _profile_attrs() -> dict[str, dict[str, str]]:
    return {
        "PK": {"S": "USER#u1"},
        "SK": {"S": "PROFILE"},
        "user_id": {"S": "u1"},
        "email": {"S": "ana@example.com"},
        "password_hash": {"S": "$2b$12$hash"},
        "created_at": {"S": "2025-12-25T00:00:00+00:00"},
    }


def test_create_user_writes_email_claim_and_profile_in_one_transaction(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    resource = boto3.session.Session(
        aws_access_key_id="placeholder", aws_secret_access_key="placeholder", region_name="us-east-1"
    ).resource("dynamodb")
    client = boto3.session.Session(
        aws_access_key_id="placeholder", aws_secret_access_key="placeholder", region_name="us-east-1"
    ).client("dynamodb")
    stubber = Stubber(client)
    stubber.activate()
    repo = DynamoDBRepository(resource, TABLE, transact_client=client)
    email_claim = {
        "PK": {"S": "EMAIL#ana@example.com"},
        "SK": {"S": "USER"},
        "user_id": {"S": "u1"},
    }
    condition = "attribute_not_exists(PK)"
    stubber.add_response(
        "transact_write_items",
        {},
        {
            "TransactItems": [
                {
                    "Put": {
                        "TableName": TABLE,
                        "Item": email_claim,
                        "ConditionExpression": condition,
                    }
                },
                {
                    "Put": {
                        "TableName": TABLE,
                        "Item": _profile_attrs(),
                        "ConditionExpression": condition,
                    }
                },
            ]
        },
    )
    repo.create_user(_user())
    stubber.assert_no_pending_responses()




def test_get_user_by_email_reads_claim_then_profile(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    repo, stubber = stubbed
    stubber.add_response(
        "get_item",
        {"Item": {"PK": {"S": "EMAIL#ana@example.com"}, "SK": {"S": "USER"}, "user_id": {"S": "u1"}}},
    )
    stubber.add_response("get_item", {"Item": _profile_attrs()})
    assert repo.get_user_by_email("ana@example.com") == _user()


def test_get_user_by_id_returns_none_for_missing_profile(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    repo, stubber = stubbed
    stubber.add_response("get_item", {})
    assert repo.get_user_by_id("u1") is None


def test_put_item_sets_keys_and_gsi1_and_converts_floats(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    repo, stubber = stubbed
    stubber.add_response(
        "put_item",
        {},
        {
            # Resource-level calls are checked before boto3 serializes them, so the expected
            # values are Python types. The float became a Decimal inside the repository.
            "TableName": TABLE,
            "Item": {
                "PK": "USER#u1",
                "SK": "TASK#t1",
                "GSI1PK": "USER#u1#STATUS#Pending",
                "GSI1SK": "2025-01-01",
                "priority_score": Decimal("0.75"),
                "postpone_count": 2,
            },
        },
    )
    repo.put_item(
        "u1",
        "TASK#t1",
        {"priority_score": 0.75, "postpone_count": 2},
        gsi1=("USER#u1#STATUS#Pending", "2025-01-01"),
    )
    stubber.assert_no_pending_responses()


def test_get_item_strips_keys_and_restores_numbers(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    repo, stubber = stubbed
    stubber.add_response(
        "get_item",
        {
            "Item": {
                "PK": {"S": "USER#u1"},
                "SK": {"S": "TASK#t1"},
                "postpone_count": {"N": "2"},
                "priority_score": {"N": "0.75"},
            }
        },
    )
    item = repo.get_item("u1", "TASK#t1")
    assert item == {"postpone_count": 2, "priority_score": 0.75}
    assert isinstance(item["postpone_count"], int)  # type: ignore[index]
    assert isinstance(item["priority_score"], float)  # type: ignore[index]


def test_get_item_missing_returns_none(stubbed: tuple[DynamoDBRepository, Stubber]) -> None:
    repo, stubber = stubbed
    stubber.add_response("get_item", {})
    assert repo.get_item("u1", "TASK#missing") is None


def test_query_items_follows_pagination(stubbed: tuple[DynamoDBRepository, Stubber]) -> None:
    repo, stubber = stubbed
    stubber.add_response(
        "query",
        {
            "Items": [{"PK": {"S": "USER#u1"}, "SK": {"S": "TASK#a"}, "title": {"S": "A"}}],
            "LastEvaluatedKey": {"PK": {"S": "USER#u1"}, "SK": {"S": "TASK#a"}},
        },
    )
    stubber.add_response(
        "query",
        {"Items": [{"PK": {"S": "USER#u1"}, "SK": {"S": "TASK#b"}, "title": {"S": "B"}}]},
    )
    assert repo.query_items("u1", "TASK#") == [{"title": "A"}, {"title": "B"}]
    stubber.assert_no_pending_responses()


def test_query_gsi1_uses_gsi1_index(stubbed: tuple[DynamoDBRepository, Stubber]) -> None:
    repo, stubber = stubbed
    stubber.add_response(
        "query",
        {
            "Items": [
                {
                    "PK": {"S": "USER#u1"},
                    "SK": {"S": "TASK#a"},
                    "GSI1PK": {"S": "USER#u1#STATUS#Pending"},
                    "GSI1SK": {"S": "2025-01-01"},
                    "title": {"S": "A"},
                }
            ]
        },
    )
    assert repo.query_gsi1("USER#u1#STATUS#Pending") == [{"title": "A"}]
    stubber.assert_no_pending_responses()
