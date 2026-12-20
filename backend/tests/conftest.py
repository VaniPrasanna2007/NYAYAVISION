import pytest

from app.core.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter_between_tests():
    """Keep sliding-window HTTP 429 enforcement isolated per test function."""
    rate_limiter.reset()
    yield
    rate_limiter.reset()
