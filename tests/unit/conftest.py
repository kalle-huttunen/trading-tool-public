"""Pytest config for the unit tier only.

Autouse env isolation guarantees that a developer's local .env never
leaks into unit tests. Integration tests must NOT import this — they
rely on real .env values to reach Postgres.
"""

import pytest


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("POSTGRES_USER", "test_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test_pw")
    monkeypatch.setenv("POSTGRES_HOST", "localhost")
    monkeypatch.setenv("POSTGRES_DB", "test_db")
