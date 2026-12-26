from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.logging_setup import register_secret

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
# The repo-root .env holds the Sarvam key shared with hello_sarvam.py.
ENV_FILES = (REPO_DIR / ".env", BACKEND_DIR / ".env")
MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    jwt_secret: SecretStr = SecretStr("")
    jwt_access_minutes: int = Field(default=15, ge=1, le=60)
    frontend_origin: str = "http://localhost:5173"

    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_chat_model: str = "sarvam-105b"
    sarvam_conversation_model: str = "sarvam-105b-conversations"
    prism_enabled: bool = False

    storage_backend: Literal["memory", "dynamodb"] = "memory"
    dynamodb_table_name: str = ""
    aws_region: str = ""
    output_dir: str = "data/outputs"

    @property
    def output_root(self) -> Path:
        """Folder for tool outputs. A relative OUTPUT_DIR is taken from the repo root."""
        path = Path(self.output_dir)
        return path if path.is_absolute() else REPO_DIR / path

    @model_validator(mode="after")
    def require_jwt_secret_outside_tests(self) -> "Settings":
        if self.app_env != "test":
            if len(self.jwt_secret.get_secret_value()) < MIN_JWT_SECRET_LENGTH:
                raise ValueError(
                    f"JWT_SECRET must be set to at least {MIN_JWT_SECRET_LENGTH} "
                    "characters outside tests."
                )
        return self

    @model_validator(mode="after")
    def require_table_name_for_dynamodb(self) -> "Settings":
        if self.storage_backend == "dynamodb" and not self.dynamodb_table_name:
            raise ValueError("DYNAMODB_TABLE_NAME must be set when STORAGE_BACKEND=dynamodb.")
        return self


@lru_cache
def get_settings() -> Settings:
    try:
        settings = Settings()
    except ValidationError as exc:
        # Pydantic's default message repeats the input values, which include secrets.
        # Report only the reason, and drop the chained traceback that repeats them too.
        reasons = "; ".join(str(error["msg"]) for error in exc.errors())
        raise ValueError(f"Invalid configuration: {reasons}") from None
    register_secret(settings.jwt_secret.get_secret_value())
    register_secret(settings.sarvam_api_key.get_secret_value())
    return settings
