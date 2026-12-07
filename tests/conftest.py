import pytest

from src.db.connection import init_db


@pytest.fixture(autouse=True)
def test_jwt_secret(monkeypatch):
    monkeypatch.setenv("WORKLOAD_JWT_SECRET", "test-only-secret-for-pytest-0123456789")


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "test.db")
    init_db(path)
    return path