import pytest

from app import create_app
from app.extensions import db

PIN = "4821"
LEA = {"nickname": "Léa", "pin": PIN, "avatar": "fox", "grade": "ce2-cm1"}


@pytest.fixture
def app():
    app = create_app("config.TestConfig")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """Client sans session. Devient connecté dès qu'un test demande aussi `player`."""
    return app.test_client()


@pytest.fixture
def player(client):
    """Inscrit Léa avec `client` : ce client garde le cookie de session (joueur connecté)."""
    response = client.post("/api/auth/register", json=LEA)
    assert response.status_code == 201
    return response.get_json()
