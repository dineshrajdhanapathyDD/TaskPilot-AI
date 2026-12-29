import logging
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from app.errors import Conflict, InvalidTransition, StorageError
from app.storage.base import (
    EMAIL_SK,
    EMAIL_TAKEN_MESSAGE,
    GSI1_PK,
    GSI1_SK,
    PK,
    PROFILE_SK,
    SK,
    STALE_CHANGE_MESSAGE,
    Change,
    UserRecord,
    change_item,
    change_log_item,
    email_claim_item,
    email_pk,
    strip_keys,
    user_from_profile_item,
    user_pk,
    user_profile_item,
    with_demo_expiry,
)

logger = logging.getLogger("app.storage")

GSI1_INDEX = "GSI1"
_UNIQUE_KEY_CONDITION = "attribute_not_exists(PK)"
_STATUS_CONDITION = "#status = :expected"
# Cancellation reasons that mean the caller's view is stale, not that the system failed.
_BUSINESS_REASONS = frozenset({"ConditionalCheckFailed", "TransactionConflict"})


def _to_dynamo(value: Any) -> Any:
    """DynamoDB rejects Python floats, so they are stored as Decimal."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: _to_dynamo(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_to_dynamo(item) for item in value]
    return value


def _from_dynamo(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {key: _from_dynamo(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(item) for item in value]
    return value


class DynamoDBRepository:
    """Single-table DynamoDB storage. Keys follow design section 4.

    Registration writes the email claim and the profile in one transaction, so a
    failed email check leaves no partial user behind.
    """

    def __init__(self, resource: Any, table_name: str, transact_client: Any | None = None) -> None:
        self._table_name = table_name
        self._table = resource.Table(table_name)
        # Transactions use a low-level client. The resource client re-serializes the values this
        # module has already serialized with TypeSerializer, so every key reached DynamoDB as a
        # map (M) instead of a string (S), and each transaction was rejected.
        self._transact_client = transact_client or boto3.client(
            "dynamodb", region_name=resource.meta.client.meta.region_name
        )
        self._serializer = TypeSerializer()

    def create_user(self, user: UserRecord) -> None:
        items = [email_claim_item(user), user_profile_item(user)]
        transact_items = [
            {
                "Put": {
                    "TableName": self._table_name,
                    "Item": {
                        key: self._serializer.serialize(value)
                        for key, value in _to_dynamo(item).items()
                    },
                    "ConditionExpression": _UNIQUE_KEY_CONDITION,
                }
            }
            for item in items
        ]
        try:
            self._transact_client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "TransactionCanceledException":
                raise
            # One reason per item, in order: [email claim, profile]. Only the email claim has a
            # condition that means "already taken". Log the reason codes only: no keys, no values.
            reasons = [
                str(reason.get("Code", "None"))
                for reason in exc.response.get("CancellationReasons", []) or []
            ]
            if reasons[:1] == ["ConditionalCheckFailed"]:
                raise Conflict(EMAIL_TAKEN_MESSAGE) from None
            logger.error("user_create_transaction_cancelled", extra={"fields": {"reasons": reasons}})
            raise StorageError() from None

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        item = self._get_raw(user_pk(user_id), PROFILE_SK)
        return user_from_profile_item(item) if item is not None else None

    def get_user_by_email(self, email: str) -> UserRecord | None:
        claim = self._get_raw(email_pk(email), EMAIL_SK)
        if claim is None:
            return None
        return self.get_user_by_id(claim["user_id"])

    def put_item(
        self,
        user_id: str,
        sk: str,
        attrs: dict[str, Any],
        *,
        gsi1: tuple[str, str] | None = None,
    ) -> None:
        item = dict(with_demo_expiry(user_id, attrs))
        item[PK] = user_pk(user_id)
        item[SK] = sk
        if gsi1 is not None:
            item[GSI1_PK], item[GSI1_SK] = gsi1
        self._table.put_item(Item=_to_dynamo(item))

    def apply_changes(self, user_id: str, changes: Sequence[Change]) -> None:
        """One transact_write_items call. Each record write checks its expected status, and
        each LogEntry must be new, so a stale or repeated transition is cancelled as a whole."""
        if not changes:
            return
        transact_items: list[dict[str, Any]] = []
        # Kind of each transact item, in request order. DynamoDB returns one cancellation reason
        # per item in the same order, so this maps a reason back to what it refers to.
        kinds: list[str] = []
        for change in changes:
            if change.expected_status is None:
                condition, names, values = _UNIQUE_KEY_CONDITION, {}, {}
            else:
                condition = _STATUS_CONDITION
                names = {"#status": "status"}
                values = {":expected": {"S": change.expected_status}}
            transact_items.append(
                self._put_request(change_item(user_id, change), condition, names, values)
            )
            kinds.append("record")
            log = change_log_item(user_id, change)
            if log is not None:
                transact_items.append(self._put_request(log, _UNIQUE_KEY_CONDITION, {}, {}))
                kinds.append("log")
        try:
            self._transact_client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "TransactionCanceledException":
                raise
            raise self._cancellation_error(exc, kinds) from None

    @staticmethod
    def _cancellation_error(exc: ClientError, kinds: list[str]) -> Exception:
        """Turn a cancelled transaction into the error the caller should see.

        A business rejection (a status that moved on, a record that now exists, a repeated log key,
        or a concurrent transaction on the same item) is an InvalidTransition. Any other reason,
        such as a validation error, throttling or an unknown code, is a StorageError, and it wins
        over a business reason in the same cancellation. Only reason codes are logged.
        """
        reasons = [
            str(reason.get("Code", "None"))
            for reason in exc.response.get("CancellationReasons", []) or []
        ]
        fields = {"reasons": reasons, "kinds": kinds[: len(reasons)]}
        has_failure = any(code != "None" for code in reasons)
        has_storage_failure = not has_failure or any(code not in _BUSINESS_REASONS and code != "None" for code in reasons)
        if has_storage_failure:
            logger.error("transition_transaction_failed", extra={"fields": fields})
            return StorageError("Could not save your change. Try again.")
        logger.info("transition_rejected", extra={"fields": fields})
        return InvalidTransition(STALE_CHANGE_MESSAGE)

    def _put_request(
        self,
        item: dict[str, Any],
        condition: str,
        names: dict[str, str],
        values: dict[str, Any],
    ) -> dict[str, Any]:
        put: dict[str, Any] = {
            "TableName": self._table_name,
            "Item": {
                key: self._serializer.serialize(value)
                for key, value in _to_dynamo(item).items()
            },
            "ConditionExpression": condition,
        }
        if names:
            put["ExpressionAttributeNames"] = names
        if values:
            put["ExpressionAttributeValues"] = values
        return {"Put": put}

    def get_item(self, user_id: str, sk: str) -> dict[str, Any] | None:
        item = self._get_raw(user_pk(user_id), sk)
        return strip_keys(item) if item is not None else None

    def query_items(self, user_id: str, sk_prefix: str) -> list[dict[str, Any]]:
        items = self._query_all(
            KeyConditionExpression=Key(PK).eq(user_pk(user_id))
            & Key(SK).begins_with(sk_prefix),
        )
        return [strip_keys(item) for item in items]

    def query_gsi1(self, gsi1_pk: str) -> list[dict[str, Any]]:
        items = self._query_all(
            IndexName=GSI1_INDEX,
            KeyConditionExpression=Key(GSI1_PK).eq(gsi1_pk),
        )
        return [strip_keys(item) for item in items]

    def _get_raw(self, pk: str, sk: str) -> dict[str, Any] | None:
        response = self._table.get_item(Key={PK: pk, SK: sk}, ConsistentRead=True)
        item = response.get("Item")
        return _from_dynamo(item) if item is not None else None

    def _query_all(self, **kwargs: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        while True:
            response = self._table.query(**kwargs)
            items.extend(_from_dynamo(item) for item in response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                return items
            kwargs["ExclusiveStartKey"] = last_key
