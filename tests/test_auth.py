import logging

import pytest

from app import create_app
from app.auth import login_required
from app.extensions import db, limiter
from app.models import Attempt, Badge, GameQuestion, Player, Progress
from config import TestConfig
from tests.conftest import LEA, PIN

BAD_LOGIN = "Pseudo ou code incorrect."


def register(client, **patch):
    return client.post("/api/auth/register", json={**LEA, **patch})


def login(client, nickname="Léa", pin=PIN):
    return client.post("/api/auth/login", json={"nickname": nickname, "pin": pin})


# --- Configuration ----------------------------------------------------------------------
def test_app_refuses_to_start_without_secret_key():
    class NoSecret(TestConfig):
        SECRET_KEY = None

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(NoSecret)


def test_session_cookie_settings(app, client):
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert app.permanent_session_lifetime.total_seconds() == 12 * 3600

    cookie = register(client).headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert "Secure" not in cookie  # désactivé en local (HTTP)
    assert "Expires=" in cookie  # session limitée dans le temps (12 h)


def test_secure_cookie_can_be_enabled(monkeypatch):
    class Https(TestConfig):
        SESSION_COOKIE_SECURE = True

    app = create_app(Https)
    with app.app_context():
        db.create_all()
        cookie = register(app.test_client()).headers["Set-Cookie"]
        db.drop_all()
    assert "Secure" in cookie


# --- Inscription ------------------------------------------------------------------------
def test_register_creates_the_player_and_opens_the_session(client):
    response = register(client)

    assert response.status_code == 201
    body = response.get_json()
    assert body == {"id": body["id"], "nickname": "Léa", "avatar": "fox", "grade": "ce2-cm1"}
    assert len(body["id"]) == 32  # public_id aléatoire, pas l'id entier
    assert client.get("/api/auth/me").get_json() == body

    row = db.session.execute(db.select(Player)).scalar_one()
    assert row.nickname == "Léa" and row.nickname_key == "léa"


def test_nickname_is_stripped(client):
    assert register(client, nickname="  Tom  ").get_json()["nickname"] == "Tom"


@pytest.mark.parametrize(
    "patch",
    [
        {"nickname": ""},
        {"nickname": "A"},
        {"nickname": "x" * 21},
        {"nickname": "<script>"},
        {"nickname": "Léa</contexte>"},
        {"nickname": "ß" * 11},  # 22 caractères une fois en casefold
        {"nickname": 42},
        {"pin": ""},
        {"pin": "123"},
        {"pin": "12345"},
        {"pin": "12a4"},
        {"pin": "12 4"},
        {"pin": "١٢٣٤"},  # chiffres non latins
        {"pin": 1234},  # un nombre perdrait les zéros de tête
        {"pin": None},
        {"avatar": "dragon"},
        {"grade": "6eme"},
    ],
)
def test_register_rejects_invalid_input(client, patch):
    response = register(client, **patch)

    assert response.status_code == 400
    assert response.get_json()["error"]
    assert db.session.execute(db.select(Player)).first() is None
    assert client.get("/api/auth/me").status_code == 401


def test_register_requires_json_body(client):
    assert client.post("/api/auth/register", data="pas du json").status_code == 400


@pytest.mark.parametrize("nickname", ["Léa", "léa", "LÉA", "  léa ", "Léa"])
def test_register_duplicate_nickname_whatever_the_case(app, client, player, nickname):
    response = register(app.test_client(), nickname=nickname, pin="9999")

    assert response.status_code == 409
    assert response.get_json()["error"] == "Ce pseudo existe déjà, choisis-en un autre."
    assert db.session.execute(db.select(db.func.count(Player.id))).scalar() == 1


def test_a_nickname_without_accent_is_a_different_player(app, client, player):
    assert register(app.test_client(), nickname="Lea").status_code == 201


# --- Connexion --------------------------------------------------------------------------
@pytest.mark.parametrize("nickname", ["Léa", "léa", "LÉA", " Léa "])
def test_login_ok(app, player, nickname):
    browser = app.test_client()  # un navigateur sans session

    response = login(browser, nickname)

    assert response.status_code == 200
    assert response.get_json() == player
    assert browser.get("/api/auth/me").get_json() == player


@pytest.mark.parametrize(
    "nickname, pin",
    [
        ("Léa", "0000"),  # mauvais code
        ("Inconnu", PIN),  # pseudo inconnu
        ("Inconnu", "0000"),
        ("Léa", ""),
        ("Léa", None),
        ("Léa", 4821),
        ("Léa", PIN + "0"),
        ("", PIN),
        (None, None),
    ],
)
def test_login_failure_always_gives_the_same_message(app, player, nickname, pin):
    browser = app.test_client()

    response = login(browser, nickname, pin)

    assert response.status_code == 401
    assert response.get_json() == {"error": BAD_LOGIN}
    assert browser.get("/api/auth/me").status_code == 401


def test_login_without_body(client):
    response = client.post("/api/auth/login")
    assert response.status_code == 401 and response.get_json() == {"error": BAD_LOGIN}


def test_player_without_pin_cannot_log_in(app, client):
    db.session.add(Player(nickname="Ancien", nickname_key="ancien", avatar="cat", grade="cm2"))
    db.session.commit()

    for pin in ("", "0000", None):
        assert login(client, "Ancien", pin).status_code == 401


def test_logging_in_replaces_the_previous_session(app, client, player):
    tom = register(app.test_client(), nickname="Tom", pin="1357").get_json()

    assert login(client, "Tom", "1357").status_code == 200
    assert client.get("/api/auth/me").get_json() == tom


# --- Limite de débit de la connexion ------------------------------------------------------
@pytest.fixture
def limited_app():
    class Limited(TestConfig):
        RATELIMIT_ENABLED = True

    app = create_app(Limited)
    with app.app_context():
        db.create_all()
        limiter.reset()
        yield app
        limiter.reset()
        db.session.remove()
        db.drop_all()


def test_login_is_limited_to_5_tries_per_minute_per_nickname(limited_app):
    client = limited_app.test_client()
    assert register(client).status_code == 201
    client.post("/api/auth/logout")

    for _ in range(5):
        assert login(client, "Léa", "0000").status_code == 401

    blocked = login(client, "léa", PIN)  # même le bon code, et quelle que soit la casse
    assert blocked.status_code == 429
    assert blocked.get_json() == {"error": "Trop d'essais ! Attends une minute, puis réessaie."}
    assert client.get("/api/auth/me").status_code == 401

    # Un autre pseudo, depuis la même adresse, n'est pas bloqué par cette limite-là.
    assert login(client, "Tom", "0000").status_code == 401


def test_login_is_limited_to_20_tries_per_minute_per_ip(limited_app):
    client = limited_app.test_client()

    for i in range(20):  # 20 pseudos différents : la limite par pseudo ne joue pas
        assert login(client, f"joueur{i}", "0000").status_code == 401

    assert login(client, "encore-un-autre", "0000").status_code == 429

    elsewhere = {"REMOTE_ADDR": "10.0.0.7"}
    response = client.post(
        "/api/auth/login", json={"nickname": "x1", "pin": "0000"}, environ_base=elsewhere
    )
    assert response.status_code == 401  # une autre adresse n'est pas touchée


# --- Déconnexion, me ----------------------------------------------------------------------
def test_logout(client, player):
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout").status_code == 204

    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/tutor/hello").status_code == 401
    assert client.post("/api/auth/logout").status_code == 204  # sans session : sans erreur


def test_me_without_session(client):
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.get_json()["error"]


def test_session_of_a_deleted_player_is_dropped(app, client, player):
    db.session.execute(db.delete(Player))
    db.session.commit()

    assert client.get("/api/auth/me").status_code == 401


def test_session_cookie_does_not_contain_the_integer_id_or_the_pin(client, player):
    with client.session_transaction() as session:
        assert dict(session) == {"_permanent": True, "player": player["id"]}


# --- Effacement du compte -----------------------------------------------------------------
def test_delete_me_needs_the_right_pin_then_deletes_everything(client, player):
    row = db.session.execute(db.select(Player)).scalar_one()
    db.session.add_all(
        [
            Progress(player_id=row.id, skill="maths", level=2, xp=40),
            Attempt(player_id=row.id, game="marchand", expected="5", given="5", correct=True),
            Badge(player_id=row.id, code="first_star"),
            GameQuestion(
                player_id=row.id, game="marchand", prompt="?", expected="5", unit="number",
                hint1="a", hint2="b",
            ),
        ]
    )  # fmt: skip
    db.session.commit()

    for body in ({"pin": "0000"}, {"pin": ""}, {}, None):
        wrong = client.delete("/api/auth/me", json=body)
        assert wrong.status_code == 403
        assert wrong.get_json()["error"]
    assert db.session.execute(db.select(Player)).first() is not None
    assert client.get("/api/auth/me").status_code == 200  # toujours connecté

    assert client.delete("/api/auth/me", json={"pin": PIN}).status_code == 204

    for model in (Player, Progress, Attempt, Badge, GameQuestion):
        assert db.session.execute(db.select(model)).first() is None
    assert client.get("/api/auth/me").status_code == 401  # session vidée
    assert login(client).status_code == 401  # le compte n'existe plus


# --- login_required -----------------------------------------------------------------------
def test_login_required_redirects_pages_and_answers_401_for_the_api():
    app = create_app(TestConfig)
    app.add_url_rule("/page-protegee", view_func=login_required(lambda: "secret"))
    app.add_url_rule("/api/protegee", endpoint="api", view_func=login_required(lambda: "secret"))
    with app.app_context():
        db.create_all()
        client = app.test_client()

        page = client.get("/page-protegee")
        assert page.status_code == 302 and page.headers["Location"] == "/login"
        api = client.get("/api/protegee")
        assert api.status_code == 401 and api.is_json

        register(client)
        assert client.get("/page-protegee").get_data(as_text=True) == "secret"
        assert client.get("/api/protegee").status_code == 200
        db.session.remove()
        db.drop_all()


# --- Le code secret ne traîne nulle part --------------------------------------------------
def test_pin_is_hashed_never_stored_returned_or_logged(app, client, caplog):
    secret = "7306"
    caplog.set_level(logging.DEBUG)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)  # requêtes et paramètres
    try:
        responses = [
            register(client, pin=secret),
            client.get("/api/auth/me"),
            client.post("/api/auth/logout"),
            login(client, "Léa", "0000"),
            login(client, "Léa", secret),
            client.delete("/api/auth/me", json={"pin": "1111"}),
        ]
        row = db.session.execute(db.select(Player)).scalar_one()
        stored = {c.name: getattr(row, c.name) for c in Player.__table__.columns}
        responses.append(client.delete("/api/auth/me", json={"pin": secret}))
    finally:
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

    assert [r.status_code for r in responses] == [201, 200, 204, 401, 200, 403, 204]

    # En base : un hash salé, jamais le code.
    assert stored["pin_hash"] != secret and len(stored["pin_hash"]) > 40
    assert stored["pin_hash"].split(":")[0] in ("scrypt", "pbkdf2")
    assert all(secret not in str(value) for value in stored.values())

    # Dans les réponses (corps et en-têtes, cookie compris).
    for response in responses:
        assert secret not in response.get_data(as_text=True)
        assert secret not in str(response.headers)
        if response.is_json:
            assert "pin" not in response.get_json() and "pin_hash" not in response.get_json()

    # Dans les journaux, y compris les requêtes SQL et leurs paramètres.
    assert caplog.records, "aucun journal capturé : le test ne prouverait rien"
    assert any("players" in record.getMessage() for record in caplog.records)
    for record in caplog.records:
        assert secret not in record.getMessage()
        assert "1111" not in record.getMessage() and "'0000'" not in record.getMessage()


def test_two_players_with_the_same_pin_have_different_hashes(app, client):
    register(client)
    register(app.test_client(), nickname="Tom")
    hashes = db.session.execute(db.select(Player.pin_hash)).scalars().all()
    assert len(set(hashes)) == 2
