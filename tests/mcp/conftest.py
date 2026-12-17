import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run async tests on asyncio only (the anyio plugin would otherwise try every backend)."""
    return "asyncio"
