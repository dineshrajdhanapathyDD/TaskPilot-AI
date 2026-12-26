"""Transactional writes: `apply_changes` on both repositories (design section 5).

The DynamoDB cases use botocore's Stubber, so no request leaves the process. The
credentials are placeholders.
"""

import boto3
import pytest
from botocore.stub import Stubber

from app.errors import InvalidTransition
from app.storage.base import Change
from app.storage.dynamodb import DynamoDBRepository
from app.storage.memory import MemoryRepository

TABLE = "taskpilot-test"
LOG_SK = "LOG#e1#2026-01-01T00:00:00+00:00#abcd1234"
LOG_ATTRS = {
    "from_status": "Pending",
    "to_status": "Planned",
    "actor": "agent",
    "reason": None,
    "ts": "2026-01-01T00:00:00+00:00",
}


def _planned_change() -> Change:
    return Change(
        sk="EXEC#e1",
        expected_status="Pending",
        attrs={"task_id": "t1", "status": "Planned"},
        log_sk=LOG_SK,
        log_attrs=LOG_ATTRS,
    )


def test_memory_apply_writes_record_and_log() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "EXEC#e1", {"task_id": "t1", "status": "Pending"})

    repo.apply_changes("u1", [_planned_change()])

    record = repo.get_item("u1", "EXEC#e1")
    assert record == {"task_id": "t1", "status": "Planned"}
    logs = repo.query_items("u1", "LOG#")
    assert logs == [LOG_ATTRS]


def test_memory_apply_is_all_or_nothing() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "EXEC#e1", {"task_id": "t1", "status": "Pending"})
    stale = Change(
        sk="EXEC#e2",
        expected_status="Pending",
        attrs={"status": "Planned"},
    )

    with pytest.raises(InvalidTransition):
        repo.apply_changes("u1", [_planned_change(), stale])

    assert repo.get_item("u1", "EXEC#e1") == {"task_id": "t1", "status": "Pending"}
    assert repo.query_items("u1", "LOG#") == []


def test_memory_apply_refuses_a_status_that_has_moved_on() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "EXEC#e1", {"task_id": "t1", "status": "Running"})

    with pytest.raises(InvalidTransition):
        repo.apply_changes("u1", [_planned_change()])


def test_memory_apply_refuses_to_create_an_existing_record() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "EXEC#e1", {"status": "Pending"})
    create = Change(sk="EXEC#e1", expected_status=None, attrs={"status": "Pending"})

    with pytest.raises(InvalidTransition):
        repo.apply_changes("u1", [create])


def test_memory_apply_refuses_a_repeated_log_key() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "EXEC#e1", {"status": "Pending"})
    repo.apply_changes("u1", [_planned_change()])
    again = Change(
        sk="EXEC#e1",
        expected_status="Planned",
        attrs={"status": "Awaiting Approval"},
        log_sk=LOG_SK,
        log_attrs=LOG_ATTRS,
    )

    with pytest.raises(InvalidTransition):
        repo.apply_changes("u1", [again])


def test_memory_apply_keeps_other_users_records_separate() -> None:
    repo = MemoryRepository()
    repo.put_item("u1", "EXEC#e1", {"status": "Pending"})

    with pytest.raises(InvalidTransition):
        repo.apply_changes("u2", [_planned_change()])

    assert repo.get_item("u1", "EXEC#e1") == {"status": "Pending"}


@pytest.fixture
def stubbed() -> tuple[DynamoDBRepository, Stubber]:
    session = boto3.session.Session(
        aws_access_key_id="placeholder",
        aws_secret_access_key="placeholder",
        region_name="us-east-1",
    )
    resource = session.resource("dynamodb")
    # Transactions use the low-level client, so that is the one stubbed here.
    client = session.client("dynamodb")
    stubber = Stubber(client)
    stubber.activate()
    return DynamoDBRepository(resource, TABLE, transact_client=client), stubber


def test_dynamodb_apply_is_one_transaction_with_status_and_log_conditions(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    repo, stubber = stubbed
    stubber.add_response(
        "transact_write_items",
        {},
        {
            "TransactItems": [
                {
                    "Put": {
                        "TableName": TABLE,
                        "Item": {
                            "PK": {"S": "USER#u1"},
                            "SK": {"S": "EXEC#e1"},
                            "task_id": {"S": "t1"},
                            "status": {"S": "Planned"},
                        },
                        "ConditionExpression": "#status = :expected",
                        "ExpressionAttributeNames": {"#status": "status"},
                        "ExpressionAttributeValues": {":expected": {"S": "Pending"}},
                    }
                },
                {
                    "Put": {
                        "TableName": TABLE,
                        "Item": {
                            "PK": {"S": "USER#u1"},
                            "SK": {"S": LOG_SK},
                            "from_status": {"S": "Pending"},
                            "to_status": {"S": "Planned"},
                            "actor": {"S": "agent"},
                            "reason": {"NULL": True},
                            "ts": {"S": "2026-01-01T00:00:00+00:00"},
                        },
                        "ConditionExpression": "attribute_not_exists(PK)",
                    }
                },
            ]
        },
    )

    repo.apply_changes("u1", [_planned_change()])

    stubber.assert_no_pending_responses()


def test_dynamodb_cancelled_transaction_becomes_invalid_transition(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    repo, stubber = stubbed
    stubber.add_client_error(
        "transact_write_items",
        service_error_code="TransactionCanceledException",
        http_status_code=400,
    )

    with pytest.raises(InvalidTransition):
        repo.apply_changes("u1", [_planned_change()])


def test_dynamodb_empty_change_list_makes_no_call(
    stubbed: tuple[DynamoDBRepository, Stubber],
) -> None:
    repo, stubber = stubbed

    repo.apply_changes("u1", [])

    stubber.assert_no_pending_responses()
