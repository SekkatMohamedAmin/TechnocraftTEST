"""Pytest fixtures for isolated SQLite backend API testing."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import Settings
from backend.app.db.base import Base
from backend.app.db.session import get_db
from backend.app.main import create_app
import backend.app.models  # noqa: F401


@pytest.fixture()
def db_session_factory(tmp_path: Path):
    db_file = tmp_path / "test_kyc.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    try:
        yield TestingSessionLocal
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        app_env="development",
        dev_auth_enabled=True,
        biometric_fixtures_enabled=True,
        jwt_secret_key="test-only-ephemeral-signing-key-32bytes!",
    )


@pytest.fixture()
def client(db_session_factory, test_settings: Settings) -> Generator[TestClient, None, None]:
    app = create_app(cfg=test_settings)

    def override_get_db() -> Generator[Session, None, None]:
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_headers_a(client: TestClient) -> dict[str, str]:
    res = client.post("/api/v1/auth/dev-login", json={"user_id": "user_a"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture()
def auth_headers_b(client: TestClient) -> dict[str, str]:
    res = client.post("/api/v1/auth/dev-login", json={"user_id": "user_b"})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}
