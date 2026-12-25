import copy
from typing import Any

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


class MemoryRepository:
    """In-process repository for tests and local runs. Data is lost on restart."""

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], dict[str, Any]] = {}

    def create_user(self, user: UserRecord) -> None:
        claim = email_claim_item(user)
        if (claim[PK], EMAIL_SK) in self._items:
            raise Conflict(EMAIL_TAKEN_MESSAGE)
        self._items[(claim[PK], EMAIL_SK)] = copy.deepcopy(claim)
        profile = user_profile_item(user)
        self._items[(profile[PK], PROFILE_SK)] = copy.deepcopy(profile)

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        item = self._items.get((user_pk(user_id), PROFILE_SK))
        return user_from_profile_item(item) if item is not None else None

    def get_user_by_email(self, email: str) -> UserRecord | None:
        claim = self._items.get((email_pk(email), EMAIL_SK))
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
        item = copy.deepcopy(attrs)
        item[PK] = user_pk(user_id)
        item[SK] = sk
        if gsi1 is not None:
            item[GSI1_PK], item[GSI1_SK] = gsi1
        self._items[(item[PK], sk)] = item

    def get_item(self, user_id: str, sk: str) -> dict[str, Any] | None:
        item = self._items.get((user_pk(user_id), sk))
        return copy.deepcopy(strip_keys(item)) if item is not None else None

    def query_items(self, user_id: str, sk_prefix: str) -> list[dict[str, Any]]:
        pk = user_pk(user_id)
        matches = [
            item
            for (item_pk, item_sk), item in self._items.items()
            if item_pk == pk and item_sk.startswith(sk_prefix)
        ]
        matches.sort(key=lambda item: item[SK])
        return [copy.deepcopy(strip_keys(item)) for item in matches]

    def query_gsi1(self, gsi1_pk: str) -> list[dict[str, Any]]:
        matches = [item for item in self._items.values() if item.get(GSI1_PK) == gsi1_pk]
        matches.sort(key=lambda item: item[GSI1_SK])
        return [copy.deepcopy(strip_keys(item)) for item in matches]
