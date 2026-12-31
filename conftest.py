"""Keep the complete test suite isolated from hosted services."""

import os


def pytest_sessionstart(session):
    """Remove live service credentials before application modules are imported."""
    for name in (
        "DATABASE_URL",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_BASE_URL",
        "OPENROUTER_API_KEY",
    ):
        os.environ.pop(name, None)
