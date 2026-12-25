from dataclasses import dataclass
from typing import Any, Protocol

PK = "PK"
SK = "SK"
GSI1_PK = "GSI1PK"
GSI1_SK = "GSI1SK"
PROFILE_SK = "PROFILE"
EMAIL_SK = "USER"
KEY_ATTRIBUTES = (PK, SK, GSI1_PK, GSI1_SK)

EMAIL_TAKEN_MESSAGE = "An account with this email already exists."


@dataclass(frozen=True)
class UserRecord:
    user_id: str
    email: str
    password_hash: str
    created_at: str


def user_pk(user_id: str) -> str:
    return f"USER#{user_id}"


def email_pk(email: str) -> str:
    return f"EMAIL#{email}"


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

    def get_item(self, user_id: str, sk: str) -> dict[str, Any] | None: ...

    def query_items(self, user_id: str, sk_prefix: str) -> list[dict[str, Any]]:
        """Return the user's records whose SK starts with `sk_prefix`, sorted by SK."""
        ...

    def query_gsi1(self, gsi1_pk: str) -> list[dict[str, Any]]:
        """Return records with the given GSI1PK, sorted by GSI1SK."""
        ...
