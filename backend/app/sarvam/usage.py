"""Monthly Sarvam usage counters, one item per model per UTC month.

DynamoDB key: PK = USAGE#<YYYY-MM>, SK = MODEL#<model>. Counters use atomic ADD updates, so
concurrent Lambda invocations do not lose increments. User data uses PK = USER#<id>, so the
two never share a partition.
"""

from collections import defaultdict
from collections.abc import Mapping
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Protocol

PERIOD_PREFIX = "USAGE#"
MODEL_PREFIX = "MODEL#"
COUNTERS: tuple[str, ...] = (
    "requests",
    "errors",
    "quota_errors",
    "rate_limited",
    "input_tokens",
    "cached_tokens",
    "output_tokens",
    "characters",
    "audio_seconds",
    "est_inr",
)


def current_period(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


class UsageStore(Protocol):
    def add(self, period: str, model: str, values: Mapping[str, float]) -> None: ...

    def read(self, period: str) -> dict[str, dict[str, float]]: ...


class MemoryUsageStore:
    """Process-local store for tests and local runs."""

    def __init__(self) -> None:
        self._data: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))

    def add(self, period: str, model: str, values: Mapping[str, float]) -> None:
        bucket = self._data[(period, model)]
        for name, value in values.items():
            bucket[name] += value

    def read(self, period: str) -> dict[str, dict[str, float]]:
        return {
            model: dict(counters)
            for (stored_period, model), counters in self._data.items()
            if stored_period == period
        }


class DynamoUsageStore:
    """Stores counters in the app's existing single table."""

    def __init__(self, table: Any) -> None:
        self._table = table

    def add(self, period: str, model: str, values: Mapping[str, float]) -> None:
        names: dict[str, str] = {}
        operands: dict[str, Decimal] = {}
        clauses: list[str] = []
        for index, (name, value) in enumerate(values.items()):
            if name not in COUNTERS:
                raise ValueError(f"unknown usage counter: {name}")
            names[f"#n{index}"] = name
            operands[f":v{index}"] = Decimal(str(round(float(value), 6)))
            clauses.append(f"#n{index} :v{index}")
        if not clauses:
            return
        self._table.update_item(
            Key={"PK": PERIOD_PREFIX + period, "SK": MODEL_PREFIX + model},
            UpdateExpression="ADD " + ", ".join(clauses),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=operands,
        )

    def read(self, period: str) -> dict[str, dict[str, float]]:
        result: dict[str, dict[str, float]] = {}
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :sk)",
            "ExpressionAttributeValues": {":pk": PERIOD_PREFIX + period, ":sk": MODEL_PREFIX},
        }
        while True:
            page = self._table.query(**kwargs)
            for item in page.get("Items", []):
                model = str(item["SK"])[len(MODEL_PREFIX):]
                result[model] = {
                    key: float(item[key]) for key in COUNTERS if key in item
                }
            last = page.get("LastEvaluatedKey")
            if not last:
                return result
            kwargs["ExclusiveStartKey"] = last


def build_usage_store(settings: Any) -> UsageStore:
    if settings.storage_backend == "dynamodb":
        import boto3

        table = boto3.resource("dynamodb").Table(settings.dynamodb_table_name)
        return DynamoUsageStore(table)
    return MemoryUsageStore()
