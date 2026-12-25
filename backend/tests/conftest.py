"""Shared fixtures. Every message in these tests is made up."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ml.evaluation.data_access import install_test_lock  # noqa: E402

install_test_lock()

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402
from backend.app.service import EmotionService  # noqa: E402


@pytest.fixture(scope="session")
def service() -> EmotionService:
    return EmotionService(Settings())


@pytest.fixture(scope="session")
def client():
    with TestClient(create_app(Settings(rate_limit=0, batch_rate_limit=0)), base_url="http://127.0.0.1") as c:
        yield c
