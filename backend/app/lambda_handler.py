"""AWS Lambda entry point. API Gateway (HTTP API) events go through Mangum into the FastAPI app.

Secrets are not stored in Lambda environment variables. The function reads them from SSM
Parameter Store SecureString parameters at cold start, using the parameter names in
`SARVAM_API_KEY_PARAM` and `JWT_SECRET_PARAM`.
"""

import os
from collections.abc import MutableMapping
from typing import Any

import boto3
from mangum import Mangum

# Maps the environment variable the app reads to the variable holding the SSM parameter name.
SECRET_ENV_MAP = {
    "SARVAM_API_KEY": "SARVAM_API_KEY_PARAM",
    "JWT_SECRET": "JWT_SECRET_PARAM",
}

_adapter: Mangum | None = None


def load_ssm_secrets(environ: MutableMapping[str, str], ssm_client: Any) -> None:
    """Fill secret env vars from SSM SecureString parameters. Existing values are kept."""
    for target, name_var in SECRET_ENV_MAP.items():
        parameter_name = environ.get(name_var, "")
        if not parameter_name or environ.get(target):
            continue
        response = ssm_client.get_parameter(Name=parameter_name, WithDecryption=True)
        environ[target] = response["Parameter"]["Value"]


def _build_adapter() -> Mangum:
    # Secrets must be in the environment before app.main is imported, because settings
    # are read when the app is built.
    load_ssm_secrets(os.environ, boto3.client("ssm"))
    from app.main import app

    return Mangum(app, lifespan="off")


def handler(event: dict[str, Any], context: Any) -> Any:
    global _adapter
    if _adapter is None:
        _adapter = _build_adapter()
    return _adapter(event, context)
