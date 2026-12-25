from decimal import Decimal
from typing import Any

from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from app.errors import Conflict
from app.storage.base import (
    EMAIL_SK,
    EMAIL_TAKEN_MESSAGE,
    GSI1_PK,
    GSI1_SK,
    PK,
    PROFILE_SK,
    SK,
    UserRecord,
    email_claim_item,
    email_pk,
    strip_keys,
    user_from_profile_item,
    user_pk,
    user_profile_item,
)

GSI1_INDEX = "GSI1"
_UNIQUE_KEY_CONDITION = "attribute_not_exists(PK)"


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

    def __init__(self, resource: Any, table_name: str) -> None:
        self._table_name = table_name
        self._table = resource.Table(table_name)
        self._client = resource.meta.client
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
            self._client.transact_write_items(TransactItems=transact_items)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "TransactionCanceledException":
                raise
            # The only condition in this transaction is the uniqueness check on the email.
            raise Conflict(EMAIL_TAKEN_MESSAGE) from None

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
        item = dict(attrs)
        item[PK] = user_pk(user_id)
        item[SK] = sk
        if gsi1 is not None:
            item[GSI1_PK], item[GSI1_SK] = gsi1
        self._table.put_item(Item=_to_dynamo(item))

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
