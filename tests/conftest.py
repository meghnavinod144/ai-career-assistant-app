import os

os.environ["CAREER_JOBS_AUTO"] = os.environ["CAREER_CLOCK"] = "0"
os.environ["CAREER_SESSION_SECRET"] = "made-up-for-tests-only"
os.environ["GOOGLE_API_KEY"] = os.environ["GEMINI_API_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import ai, auth, db  # noqa: E402
from app.main import app  # noqa: E402

HEADERS = {"X-Career-App": "1"}


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_DB", str(tmp_path / "test.db"))
    auth._failures.clear()
    db.setup()


@pytest.fixture
def fake(monkeypatch):
    """Replace the AI: set fake.answer to what it should say; read fake.data for what it saw."""
    class Fake:
        answer, data, task = None, "", ""

    def ask(user_id, task, data, shape, files=None, names=None):
        Fake.data, Fake.task = data, task
        return shape.model_validate(Fake.answer)

    monkeypatch.setattr(ai, "ask", ask)
    return Fake


def person(name="Asha Rao", email="asha@example.com", agree=True):
    client = TestClient(app, headers=HEADERS)
    made = client.post("/api/signup", json={"name": name, "email": email,
                                            "password": "made-up-for-tests"})
    assert made.status_code == 200, made.text
    if agree:
        client.post("/api/agree", json={})
    return client


@pytest.fixture
def asha():
    return person()
