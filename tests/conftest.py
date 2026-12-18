import os
import secrets
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

scratch = tempfile.TemporaryDirectory()
os.environ.update(
    LLM_MODE="mock",
    LANGSMITH_TRACING="false",
    DATABASE_URL=f"sqlite:///{scratch.name}/default.db",
    CHROMA_PERSIST_DIRECTORY=str(Path(scratch.name) / "chroma"),
    JWT_SECRET_KEY=secrets.token_hex(32),
)

from app import database as d, graph, security, main  # noqa: E402
from scripts.seed_database import seed, ROLES  # noqa: E402

password = secrets.token_urlsafe()
hashes = {role: security.hash_password(password) for role in ROLES}


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/cases.db")
    monkeypatch.setattr(d, "engine", engine)
    monkeypatch.setattr(graph, "CHECKPOINT", str(tmp_path / "graph.db"))
    monkeypatch.setattr(main, "limiter", security.Limiter())
    seed(hashes)
    with TestClient(main.app) as c:
        yield c
    engine.dispose()


@pytest.fixture
def headers(client):
    def authorize(role):
        response = client.post("/api/v1/auth/login", json={"username": role, "password": password})
        assert response.status_code == 200
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    return authorize
