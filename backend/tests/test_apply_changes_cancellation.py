"""apply_changes cancellation handling. Each case builds a cancelled transaction with the reason
codes DynamoDB returns (one per transact item, in order) and checks the error the caller sees.
The fake client sends nothing over the network."""

import logging

import boto3
import pytest
from botocore.exceptions import ClientError

from app.errors import InvalidTransition, StorageError
from app.storage.base import STALE_CHANGE_MESSAGE, Change
from app.storage.dynamodb import DynamoDBRepository

TABLE = "taskpilot-test"
USER = "u1"
SECRET_STATUS = "SECRET-STATUS-VALUE-DO-NOT-LOG"
SECRET_TASK_TITLE = "SECRET-TASK-TITLE-DO-NOT-LOG"
GENERIC_STORAGE_MESSAGE = "Could not save your change. Try again."


class FakeTransactionClient:
    def __init__(self, error_code: str = "TransactionCanceledException", reasons: list[str] | None = None) -> None:
        self._error_code = error_code
        self._reasons = reasons

    def transact_write_items(self, **kwargs: object) -> None:
        error: dict = {"Error": {"Code": self._error_code, "Message": "cancelled"}, "ResponseMetadata": {}}
        if self._reasons is not None:
            error["CancellationReasons"] = [{"Code": code} for code in self._reasons]
        raise ClientError(error, "TransactWriteItems")


def _repo(client: FakeTransactionClient) -> DynamoDBRepository:
    resource = boto3.session.Session(
        aws_access_key_id="placeholder", aws_secret_access_key="placeholder", region_name="ap-south-1"
    ).resource("dynamodb")
    return DynamoDBRepository(resource, TABLE, transact_client=client)


def _status_change(sk: str = "EXEC#e1", with_log: bool = True) -> Change:
    return Change(
        sk=sk,
        expected_status="Pending",
        attrs={"status": "Planned", "task_id": "t1"},
        log_sk=f"LOG#{sk}#2026-01-01T00:00:00+00:00#abcd1234" if with_log else None,
        log_attrs={"from_status": SECRET_STATUS, "reason": SECRET_TASK_TITLE} if with_log else None,
    )


def _create_change(sk: str = "TASK#new") -> Change:
    return Change(sk=sk, expected_status=None, attrs={"status": "Pending", "title": SECRET_TASK_TITLE})


def _apply(client: FakeTransactionClient, changes: list[Change]) -> None:
    _repo(client).apply_changes(USER, changes)


# Business rejections: the caller's view is stale, so the response is InvalidTransition.

def test_status_moved_on_is_an_invalid_transition() -> None:
    with pytest.raises(InvalidTransition) as info:
        _apply(FakeTransactionClient(reasons=["ConditionalCheckFailed", "None"]), [_status_change()])
    assert info.value.message == STALE_CHANGE_MESSAGE


def test_creating_a_record_that_exists_is_an_invalid_transition() -> None:
    with pytest.raises(InvalidTransition):
        _apply(FakeTransactionClient(reasons=["ConditionalCheckFailed"]), [_create_change()])


def test_repeated_log_key_is_an_invalid_transition() -> None:
    with pytest.raises(InvalidTransition):
        _apply(FakeTransactionClient(reasons=["None", "ConditionalCheckFailed"]), [_status_change()])


def test_concurrent_transaction_on_the_same_item_is_an_invalid_transition() -> None:
    with pytest.raises(InvalidTransition):
        _apply(FakeTransactionClient(reasons=["TransactionConflict", "None"]), [_status_change()])


# Storage failures: the system failed, so the response is a generic StorageError.

@pytest.mark.parametrize(
    "reasons",
    [
        ["ValidationError", "None"],
        ["None", "ValidationError"],
        ["ProvisionedThroughputExceeded", "None"],
        ["ThrottlingError", "None"],
        ["ItemCollectionSizeLimitExceeded", "None"],
        ["SomeNewCodeNobodyHandled", "None"],
    ],
)
def test_validation_throttling_and_unknown_reasons_are_storage_errors(reasons: list[str]) -> None:
    with pytest.raises(StorageError) as info:
        _apply(FakeTransactionClient(reasons=reasons), [_status_change()])
    assert info.value.message == GENERIC_STORAGE_MESSAGE


def test_a_storage_reason_beats_a_business_reason_in_the_same_cancellation() -> None:
    with pytest.raises(StorageError):
        _apply(FakeTransactionClient(reasons=["ConditionalCheckFailed", "ValidationError"]), [_status_change()])


def test_cancellation_without_reasons_is_a_storage_error() -> None:
    with pytest.raises(StorageError):
        _apply(FakeTransactionClient(reasons=None), [_status_change()])


def test_cancellation_with_only_clean_items_is_a_storage_error() -> None:
    with pytest.raises(StorageError):
        _apply(FakeTransactionClient(reasons=["None", "None"]), [_status_change()])


def test_non_cancellation_errors_are_not_mapped() -> None:
    with pytest.raises(ClientError) as info:
        _apply(FakeTransactionClient(error_code="AccessDeniedException"), [_status_change()])
    assert info.value.response["Error"]["Code"] == "AccessDeniedException"


# Reason-to-item alignment across several changes: reasons follow the request order of
# record, log, record, log, and so on.

def test_reason_index_maps_to_the_right_item_across_changes() -> None:
    changes = [_status_change("EXEC#a"), _status_change("EXEC#b")]
    # Index 3 is the log for the second change. It is a repeated key, a business rejection.
    with pytest.raises(InvalidTransition):
        _apply(FakeTransactionClient(reasons=["None", "None", "None", "ConditionalCheckFailed"]), changes)


def test_logged_kinds_follow_the_request_order(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="app.storage")
    changes = [_status_change("EXEC#a"), _status_change("EXEC#b")]
    with pytest.raises(StorageError):
        _apply(FakeTransactionClient(reasons=["None", "None", "None", "ValidationError"]), changes)

    records = [r for r in caplog.records if r.name == "app.storage"]
    fields = records[-1].__dict__["fields"]
    assert fields["kinds"] == ["record", "log", "record", "log"]
    assert fields["reasons"] == ["None", "None", "None", "ValidationError"]


# Logging: reason codes and item kinds only. No status values, titles, keys, or DynamoDB messages.

def test_logs_hold_reason_codes_and_kinds_but_no_record_data(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="app.storage")
    with pytest.raises(StorageError):
        _apply(FakeTransactionClient(reasons=["ValidationError", "None"]), [_status_change(), _create_change()])

    logged = " | ".join(f"{r.getMessage()} {r.__dict__.get('fields')}" for r in caplog.records)
    assert "ValidationError" in logged
    assert SECRET_STATUS not in logged
    assert SECRET_TASK_TITLE not in logged
    assert "EXEC#e1" not in logged
    assert "cancelled" not in logged  # the DynamoDB message text is never logged


def test_business_rejections_are_logged_at_info_not_error(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="app.storage")
    with pytest.raises(InvalidTransition):
        _apply(FakeTransactionClient(reasons=["ConditionalCheckFailed", "None"]), [_status_change()])

    levels = {r.getMessage(): r.levelno for r in caplog.records if r.name == "app.storage"}
    assert levels.get("transition_rejected") == logging.INFO
    assert "transition_transaction_failed" not in levels


def test_storage_failures_are_logged_at_error(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="app.storage")
    with pytest.raises(StorageError):
        _apply(FakeTransactionClient(reasons=["ValidationError", "None"]), [_status_change()])

    levels = {r.getMessage(): r.levelno for r in caplog.records if r.name == "app.storage"}
    assert levels.get("transition_transaction_failed") == logging.ERROR


def test_error_messages_expose_neither_reason_codes_nor_dynamodb_text() -> None:
    with pytest.raises(StorageError) as info:
        _apply(FakeTransactionClient(reasons=["ValidationError", "None"]), [_status_change()])
    assert "ValidationError" not in info.value.message
    assert "cancelled" not in info.value.message

    with pytest.raises(InvalidTransition) as stale:
        _apply(FakeTransactionClient(reasons=["ConditionalCheckFailed", "None"]), [_status_change()])
    assert "ConditionalCheckFailed" not in stale.value.message
