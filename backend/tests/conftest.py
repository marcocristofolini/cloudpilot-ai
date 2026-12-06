import os

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "sqlite://")
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["TERRAFORM_VALIDATE"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import ai_gateway  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Team  # noqa: E402
from app.seed import seed  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_state():
    """Clean schema + seed + fresh gateway (rate-limit state) for every test."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    ai_gateway._gateway = None
    yield
    ai_gateway._gateway = None


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client():
    return TestClient(app)


def auth(user: str) -> dict[str, str]:
    return {"Authorization": f"Bearer demo:{user}"}


@pytest.fixture
def payments(db):
    return db.scalar(select(Team).where(Team.name == "payments"))


@pytest.fixture
def app_id(client):
    def _get(user: str, name: str) -> str:
        return next(a["id"] for a in client.get("/api/applications", headers=auth(user)).json() if a["name"] == name)

    return _get


@pytest.fixture
def submit(client, app_id):
    def _submit(user: str, text: str, application: str = "payments-api", **extra):
        body = {"text": text, "application_id": app_id(user, application), **extra}
        return client.post("/api/requests", json=body, headers=auth(user))

    return _submit
