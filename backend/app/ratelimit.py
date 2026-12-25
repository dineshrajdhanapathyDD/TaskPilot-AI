from limits import parse
from limits.storage import MemoryStorage
from limits.strategies import FixedWindowRateLimiter
from slowapi import Limiter
from slowapi.util import get_remote_address

LOGIN_RATE = "5/minute"
SARVAM_USER_RATE = "20/minute"
EXECUTION_USER_RATE = "30/minute"

# Per-IP limit for login. Applied with `@limiter.limit(LOGIN_RATE)` on the route.
limiter = Limiter(key_func=get_remote_address)


class EmailRateLimit:
    """Fixed-window limit keyed by a string, such as a login email.

    The IP limit cannot see the email, which lives in the request body, so the login
    route calls `allow()` itself.
    """

    def __init__(self, rate: str) -> None:
        self._rate = parse(rate)
        self._strategy = FixedWindowRateLimiter(MemoryStorage())

    def allow(self, key: str) -> bool:
        """Count one attempt for `key`. Returns False once the window limit is reached."""
        return self._strategy.hit(self._rate, key)

    def reset(self) -> None:
        self._strategy = FixedWindowRateLimiter(MemoryStorage())


login_email_limit = EmailRateLimit(LOGIN_RATE)
# Per signed-in user, shared by every route that calls Sarvam (design section 12).
sarvam_user_limit = EmailRateLimit(SARVAM_USER_RATE)
# Per signed-in user, for execution routes (design section 12).
execution_user_limit = EmailRateLimit(EXECUTION_USER_RATE)


def reset_rate_limits() -> None:
    """Clear all counters. Tests call this between cases."""
    limiter.reset()
    login_email_limit.reset()
    sarvam_user_limit.reset()
    execution_user_limit.reset()
