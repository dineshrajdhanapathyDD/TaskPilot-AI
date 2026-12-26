"""Registration: only a taken email is a 409. Any other failed transaction is a 500, and its log
line holds reason codes only, never the email, password hash, user id, or the key values."""

import logging

import boto3
import pytest
from botocore.exceptions import ClientError

from app.errors import Conflict, StorageError
from app.storage.base import UserRecord
from app.storage.dynamodb import DynamoDBRepository

TABLE = "taskpilot-test"
SECRET_EMAIL = "secret-person@example.com"
SECRET_HASH = "$2b$12$SECRETHASHVALUEthatMustNotAppearInLogs0000000000000"


def _user() -> UserRecord:
    return UserRecord(
        user_id="u-secret-id-123",
        email=SECRET_EMAIL,
        password_hash=SECRET_HASH,
        created_at="2026-12-26T00:00:00+00:00",
    )


class FakeTransactionClient:
    """Stands in for the DynamoDB client. Raises the transaction error it is given."""

    def __init__(self, reasons: list[str] | None) -> None:
        self._reasons = reasons

    def transact_write_items(self, **kwargs: object) -> None:
        error = {
            "Error": {
                "Code": "TransactionCanceledException",
                "Message": "Transaction cancelled, please refer cancellation reasons for specific reasons",
            },
            "CancellationReasons": [{"Code": code} for code in (self._reasons or [])],
            "ResponseMetadata": {"HTTPStatusCode": 400},
        }
        raise ClientError(error, "TransactWriteItems")


def _repo(reasons: list[str] | None) -> DynamoDBRepository:
    resource = boto3.session.Session(
        aws_access_key_id="placeholder",
        aws_secret_access_key="placeholder",
        region_name="ap-south-1",
    ).resource("dynamodb")
    repo = DynamoDBRepository(resource, TABLE)
    repo._transact_client = FakeTransactionClient(reasons)  # type: ignore[attr-defined]
    return repo


def test_taken_email_is_a_conflict_when_the_claim_item_fails_its_condition() -> None:
    with pytest.raises(Conflict):
        _repo(["ConditionalCheckFailed", "None"]).create_user(_user())


def test_profile_item_failure_is_a_server_error_not_a_duplicate(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.ERROR, logger="app.storage")
    with pytest.raises(StorageError):
        _repo(["None", "ConditionalCheckFailed"]).create_user(_user())

    assert any(
        record.name == "app.storage" and record.getMessage() == "user_create_transaction_cancelled"
        for record in caplog.records
    )


def test_missing_reasons_are_a_server_error(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.ERROR, logger="app.storage")
    with pytest.raises(StorageError):
        _repo(None).create_user(_user())


def test_log_lines_hold_reason_codes_and_no_user_data(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with pytest.raises(StorageError):
        _repo(["ValidationError", "None"]).create_user(_user())

    logged = " ".join(f"{record.getMessage()} {record.__dict__}" for record in caplog.records)
    assert "ValidationError" in logged
    assert SECRET_EMAIL not in logged
    assert SECRET_HASH not in logged
    assert "u-secret-id-123" not in logged


def test_storage_error_response_does_not_repeat_internal_detail() -> None:
    with pytest.raises(StorageError) as info:
        _repo(["ValidationError", "None"]).create_user(_user())
    assert info.value.message == "Could not save your account. Try again."
    assert "ValidationError" not in info.value.message
