from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol
from uuid import uuid4

PK = "PK"
SK = "SK"
GSI1_PK = "GSI1PK"
GSI1_SK = "GSI1SK"
PROFILE_SK = "PROFILE"
EMAIL_SK = "USER"
KEY_ATTRIBUTES = (PK, SK, GSI1_PK, GSI1_SK)
EMAIL_TAKEN_MESSAGE = "An account with this email already exists."
STALE_CHANGE_MESSAGE = "This record changed before the update. Reload and try again."
DEMO_SESSION_DAYS = 7


def demo_expiry() -> int:
    return int((datetime.now(timezone.utc) + timedelta(days=DEMO_SESSION_DAYS)).timestamp())


def with_demo_expiry(user_id: str, attrs: dict[str, Any]) -> dict[str, Any]:
    if not user_id.startswith("demo-"):
        return attrs
    return {**attrs, "expires_at": demo_expiry()}


@dataclass(frozen=True)
class UserRecord:
    user_id: str
    email: str
    password_hash: str
    created_at: str


@dataclass(frozen=True)
class Change:
    """One write in `Repository.apply_changes`.

    `expected_status` is the status the stored record must have now. None means the record
    must not exist yet. `attrs` is the full record after the change, without key attributes.
    `log_sk` and `log_attrs` add a LogEntry in the same transaction.
    """

    sk: str
    expected_status: str | None
    attrs: dict[str, Any]
    gsi1: tuple[str, str] | None = None
    log_sk: str | None = None
    log_attrs: dict[str, Any] | None = None


def user_pk(user_id: str) -> str:
    return f"USER#{user_id}"


def task_gsi1(user_id: str, task: dict[str, Any]) -> tuple[str, str]:
    """GSI1 key for a task: its status, then its deadline (or creation time when it has none)."""
    return (f"USER#{user_id}#STATUS#{task['status']}", task["deadline"] or task["created_at"])


def email_pk(email: str) -> str:
    return f"EMAIL#{email}"


def log_key(entity_id: str, ts: str) -> str:
    """LogEntry sort key. The random suffix keeps two writes in the same clock tick apart."""
    return f"LOG#{entity_id}#{ts}#{uuid4().hex[:8]}"


def change_item(user_id: str, change: Change) -> dict[str, Any]:
    item = dict(with_demo_expiry(user_id, change.attrs))
    item[PK] = user_pk(user_id)
    item[SK] = change.sk
    if change.gsi1 is not None:
        item[GSI1_PK], item[GSI1_SK] = change.gsi1
    return item


def change_log_item(user_id: str, change: Change) -> dict[str, Any] | None:
    if change.log_sk is None:
        return None
    return {PK: user_pk(user_id), SK: change.log_sk, **(change.log_attrs or {})}


def user_profile_item(user: UserRecord) -> dict[str, Any]:
    return {
        PK: user_pk(user.user_id),
        SK: PROFILE_SK,
        "user_id": user.user_id,
        "email": user.email,
        "password_hash": user.password_hash,
        "created_at": user.created_at,
    }


def email_claim_item(user: UserRecord) -> dict[str, Any]:
    return {PK: email_pk(user.email), SK: EMAIL_SK, "user_id": user.user_id}


def user_from_profile_item(item: dict[str, Any]) -> UserRecord:
    return UserRecord(
        user_id=item["user_id"],
        email=item["email"],
        password_hash=item["password_hash"],
        created_at=item["created_at"],
    )


def strip_keys(item: dict[str, Any]) -> dict[str, Any]:
    """Return the record attributes without the table key attributes."""
    return {key: value for key, value in item.items() if key not in KEY_ATTRIBUTES}


class Repository(Protocol):
    """Storage for users and per-user records in the single-table layout (design section 4).

    Every per-user record lives under `USER#<user_id>`, so a lookup with another user's
    ID never reaches that user's records. Duplicate emails raise `Conflict`.
    """

    def create_user(self, user: UserRecord) -> None: ...

    def get_user_by_id(self, user_id: str) -> UserRecord | None: ...

    def get_user_by_email(self, email: str) -> UserRecord | None: ...

    def put_item(
        self,
        user_id: str,
        sk: str,
        attrs: dict[str, Any],
        *,
        gsi1: tuple[str, str] | None = None,
    ) -> None:
        """Create or replace one record. `gsi1` sets GSI1PK and GSI1SK when given."""
        ...

    def apply_changes(self, user_id: str, changes: Sequence[Change]) -> None:
        """Apply every change in one transaction, or none of them.

        Raises `InvalidTransition` when a record is not in its expected status, or when a
        change would create a record that already exists.
        """
        ...

    def get_item(self, user_id: str, sk: str) -> dict[str, Any] | None: ...

    def query_items(self, user_id: str, sk_prefix: str) -> list[dict[str, Any]]:
        """Return the user's records whose SK starts with `sk_prefix`, sorted by SK."""
        ...

    def query_gsi1(self, gsi1_pk: str) -> list[dict[str, Any]]:
        """Return records with the given GSI1PK, sorted by GSI1SK."""
        ...
