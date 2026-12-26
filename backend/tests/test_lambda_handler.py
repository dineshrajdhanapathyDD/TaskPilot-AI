from app.lambda_handler import load_ssm_secrets


class FakeSsm:
    def __init__(self, values: dict[str, str]) -> None:
        self.values = values
        self.requests: list[dict] = []

    def get_parameter(self, Name: str, WithDecryption: bool) -> dict:
        self.requests.append({"Name": Name, "WithDecryption": WithDecryption})
        return {"Parameter": {"Value": self.values[Name]}}


def test_loads_both_secrets_from_ssm_as_secure_strings():
    environ = {
        "SARVAM_API_KEY_PARAM": "/taskpilot/demo/sarvam-api-key",
        "JWT_SECRET_PARAM": "/taskpilot/demo/jwt-secret",
    }
    ssm = FakeSsm({"/taskpilot/demo/sarvam-api-key": "key-value", "/taskpilot/demo/jwt-secret": "jwt-value"})

    load_ssm_secrets(environ, ssm)

    assert environ["SARVAM_API_KEY"] == "key-value"
    assert environ["JWT_SECRET"] == "jwt-value"
    assert all(request["WithDecryption"] for request in ssm.requests)


def test_existing_values_are_not_overwritten_or_refetched():
    environ = {
        "SARVAM_API_KEY_PARAM": "/taskpilot/demo/sarvam-api-key",
        "SARVAM_API_KEY": "already-set",
    }
    ssm = FakeSsm({})

    load_ssm_secrets(environ, ssm)

    assert environ["SARVAM_API_KEY"] == "already-set"
    assert ssm.requests == []


def test_missing_parameter_names_are_skipped():
    environ: dict[str, str] = {}
    ssm = FakeSsm({})

    load_ssm_secrets(environ, ssm)

    assert "SARVAM_API_KEY" not in environ
    assert "JWT_SECRET" not in environ
    assert ssm.requests == []
