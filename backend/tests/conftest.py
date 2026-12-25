import os

import pytest

# Tests run as APP_ENV=test so Settings does not require JWT_SECRET. Set before app imports.
os.environ["APP_ENV"] = "test"

from app.ratelimit import reset_rate_limits  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_rate_limits() -> None:
    # Rate-limit counters are process-wide, so each test starts with empty counters.
    reset_rate_limits()
