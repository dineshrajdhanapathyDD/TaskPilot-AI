from typing import TYPE_CHECKING

from app.storage.base import Repository
from app.storage.memory import MemoryRepository

if TYPE_CHECKING:
    from app.config import Settings

__all__ = ["Repository", "MemoryRepository", "build_repository"]


def build_repository(settings: "Settings") -> Repository:
    if settings.storage_backend == "dynamodb":
        import boto3

        from app.storage.dynamodb import DynamoDBRepository

        region = settings.aws_region or None
        resource = boto3.resource("dynamodb", region_name=region)
        return DynamoDBRepository(resource, settings.dynamodb_table_name)
    return MemoryRepository()
