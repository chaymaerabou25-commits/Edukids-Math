"""Pages HTML : /, /login et /dashboard (les API sont testées dans test_auth et test_routes)."""

from html.parser import HTMLParser

import pytest

from app.models import AVATARS, GRADES
from tests.conftest import PIN

LESSONS = {
    "addition-20": "cp-ce1",
    "soustraction-20": "cp-ce1",
    "addition-soustraction-100": "cp-ce1",
    "monnaie-euros": "cp-ce1",
    "tables": "ce2-cm1",
    "addition-retenue": "ce2-cm1",
    "monnaie-rendre": "ce2-cm1",
    "multiplication-2-chiffres": "cm2",
    "division": "cm2",
    "fractions": "cm2",
    "monnaie-centimes": "cm2",
}


class _Tags(HTMLParser):
    """Liste (balise, attributs) de toutes les balises ouvrantes d'une page."""

    def __init__(self, html: str):
        super().__init__()
        self.tags: list[tuple[str, dict]] = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def having(self, attribute: str) -> list[dict]:
        return [attrs for _, attrs in self.tags if attribute in attrs]

    def by_id(self, element_id: str) -> dict:
        return next(attrs for _, attrs in self.tags if attrs.get("id") == element_id)


def _page(client, url: str) -> _Tags:
    response = client.get(url)
    assert response.status_code == 200
    return _Tags(response.get_data(as_text=True))


# --- Redirections -------------------------------------------------------------------------
def test_home_redirects_to_login_without_a_session(client):
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_home_redirects_to_the_dashboard_with_a_session(client, player):
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"] == "/dashboard"


def test_dashboard_redirects_to_login_without_a_session(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


def test_login_redirects_to_the_dashboard_with_a_session(client, player):
    response = client.get("/login")
    assert response.status_code == 302
    assert response.headers["Location"] == "/dashboard"


def test_dashboard_is_closed_again_after_logout(client, player):
    assert client.get("/dashboard").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/dashboard").status_code == 302
    assert client.get("/login").status_code == 200


def test_dashboard_is_closed_once_the_account_is_erased(client, player):
    assert client.delete("/api/auth/me", json={"pin": PIN}).status_code == 204
    assert client.get("/dashboard").headers["Location"] == "/login"


def test_pages_are_not_kept_in_the_browser_cache(client, player):
    # Sinon « Précédent » réafficherait le tableau de bord après la déconnexion.
    assert "no-store" in client.get("/dashboard").headers["Cache-Control"]
    client.post("/api/auth/logout")
    assert "no-store" in client.get("/login").headers["Cache-Control"]


def test_old_home_page_files_are_gone(app):
    import os

    assert not os.path.exists(os.path.join(app.template_folder, "index.html"))
    assert not os.path.exists(os.path.join(app.static_folder, "js", "hello.js"))


# --- /login -------------------------------------------------------------------------------
def test_login_page_has_two_keyboard_tabs(client):
    page = _page(client, "/login")
    tabs = [attrs for attrs in page.having("role") if attrs["role"] == "tab"]
    panels = [attrs for attrs in page.having("role") if attrs["role"] == "tabpanel"]

    assert len(tabs) == 2 and len(panels) == 2
    assert [tab["aria-selected"] for tab in tabs] == ["true", "false"]
    assert [tab["tabindex"] for tab in tabs] == ["0", "-1"]  # une seule étape de tabulation
    assert [tab["aria-controls"] for tab in tabs] == [panel["id"] for panel in panels]
    assert [panel["aria-labelledby"] for panel in panels] == [tab["id"] for tab in tabs]
    assert any(attrs["role"] == "tablist" for attrs in page.having("role"))


def test_login_page_texts(client):
    html = client.get("/login").get_data(as_text=True)
    assert "Je me connecte" in html
    assert "Je crée mon compte" in html
    assert "N'écris pas ton nom de famille. Retiens bien ton code !" in html


@pytest.mark.parametrize("field", ["login-pin", "register-pin", "register-pin2"])
def test_secret_code_fields_are_hidden_and_numeric(client, field):
    attrs = _page(client, "/login").by_id(field)
    assert attrs["type"] == "password"
    assert attrs["inputmode"] == "numeric"
    assert attrs["maxlength"] == "4"


def test_login_page_offers_every_avatar_and_grade(client):
    page = _page(client, "/login")
    radios = [attrs for attrs in page.having("name") if attrs.get("type") == "radio"]
    assert tuple(r["value"] for r in radios if r["name"] == "avatar") == AVATARS
    assert tuple(r["value"] for r in radios if r["name"] == "grade") == GRADES


def test_every_form_field_has_a_label(client, player):
    for url in ("/dashboard", "/login"):
        if url == "/login":
            client.post("/api/auth/logout")
        page = _page(client, url)
        labelled = {attrs["for"] for tag, attrs in page.tags if tag == "label" and "for" in attrs}
        # Les boutons radio sont dans leur <label> ; les autres champs ont un <label for>.
        fields = [
            attrs
            for tag, attrs in page.tags
            if tag in ("input", "select", "textarea") and attrs.get("type") != "radio"
        ]
        assert fields
        for attrs in fields:
            assert attrs.get("id") in labelled, attrs


def test_error_messages_are_announced(client, player):
    assert _page(client, "/dashboard").by_id("erase-error")["aria-live"] == "assertive"
    client.post("/api/auth/logout")
    page = _page(client, "/login")
    assert page.by_id("login-error")["aria-live"] == "assertive"
    assert page.by_id("register-error")["aria-live"] == "assertive"


# --- /dashboard ---------------------------------------------------------------------------
def test_dashboard_has_the_eleven_lessons_with_their_grade(client, player):
    cards = _page(client, "/dashboard").having("data-lesson")

    assert len(cards) == 11
    assert {card["data-lesson"]: card["data-grade"] for card in cards} == LESSONS


def _game_links(page: _Tags) -> list[dict]:
    return [a for tag, a in page.tags if tag == "a" and a.get("href", "").startswith("/jeu/maths")]


def test_each_lesson_has_a_practice_link(client, player):
    page = _page(client, "/dashboard")
    targets = [attrs["href"] for attrs in _game_links(page)]
    for lesson in LESSONS:
        assert targets.count(f"/jeu/maths?lesson={lesson}") == 1
    assert "S'entraîner" in client.get("/dashboard").get_data(as_text=True)
    # Quatre liens « S'entraîner » sur la page : chacun dit de quelle leçon il s'agit.
    labels = [a["aria-label"] for a in _game_links(page) if "lesson=" in a["href"]]
    assert len(set(labels)) == 11 and all(label.startswith("S'entraîner") for label in labels)


def test_games_and_practice_links_are_active(client, player):
    page = _page(client, "/dashboard")
    links = _game_links(page)

    assert {"/jeu/maths?game=eclair", "/jeu/maths?game=marchand"} <= {a["href"] for a in links}
    assert len(links) == 13  # 2 jeux + 11 leçons
    for attrs in links:
        assert "aria-disabled" not in attrs and "data-href" not in attrs
    assert not page.having("data-href") and not page.having("aria-disabled")

    html = client.get("/dashboard").get_data(as_text=True)
    assert "Calcul éclair" in html and "Le marchand" in html and "bientôt" not in html


def test_dashboard_is_the_same_static_page_for_every_player(app, client, player):
    other = app.test_client()
    other.post(
        "/api/auth/register",
        json={"nickname": "Tom", "pin": "1357", "avatar": "cat", "grade": "cm2"},
    )
    html = client.get("/dashboard").get_data(as_text=True)

    assert html == other.get("/dashboard").get_data(as_text=True)
    assert "Léa" not in html  # pseudo, avatar et niveau arrivent par /api/auth/me


def test_dashboard_has_the_account_buttons_and_the_erase_dialog(client, player):
    page = _page(client, "/dashboard")
    html = client.get("/dashboard").get_data(as_text=True)

    assert "Déconnexion" in html and "Effacer mon compte" in html
    assert any(tag == "dialog" for tag, _ in page.tags)
    pin = page.by_id("erase-pin")
    assert pin["type"] == "password" and pin["inputmode"] == "numeric"


def test_dashboard_has_the_microphone_and_no_gemini_call_on_load(app, client, player):
    class Spy:
        configured = True
        calls = 0

        def reply(self, *args, **kwargs):
            Spy.calls += 1
            raise AssertionError("aucun appel Gemini au chargement")

    app.extensions["kiko_llm"] = Spy()
    html = client.get("/dashboard").get_data(as_text=True)

    assert Spy.calls == 0
    assert 'id="mic-btn"' in html
    assert html.index("js/voice.js") < html.index("js/dashboard.js")
    # Le message d'accueil est local : aucun script de la page n'appelle /api/tutor/hello.
    for script in ("api.js", "voice.js", "dashboard.js"):
        with open(f"{app.static_folder}/js/{script}", encoding="utf-8") as handle:
            assert "tutor/hello" not in handle.read()


# --- /jeu/maths ---------------------------------------------------------------------------
@pytest.mark.parametrize("query", ["", "?game=eclair", "?game=marchand", "?lesson=tables"])
def test_game_page_needs_a_session(client, query):
    response = client.get(f"/jeu/maths{query}")
    assert response.status_code == 302
    assert response.headers["Location"] == "/login"


@pytest.mark.parametrize("query", ["?game=eclair", "?game=marchand", "?lesson=tables", "", "?game=x"])
def test_game_page_is_the_same_static_page_whatever_the_url(client, player, query):
    # La page lit game ou lesson dans l'URL, côté navigateur : le serveur n'y met rien.
    response = client.get(f"/jeu/maths{query}")
    assert response.status_code == 200
    assert response.get_data(as_text=True) == client.get("/jeu/maths").get_data(as_text=True)
    assert "no-store" in response.headers["Cache-Control"]


def test_game_page_has_the_microphone_the_keypad_and_the_end_screen(client, player):
    page = _page(client, "/jeu/maths")
    html = client.get("/jeu/maths").get_data(as_text=True)

    assert page.by_id("math-mic")["data-state"] == "ready"
    keys = [attrs["data-key"] for attrs in page.having("data-key")]
    assert sorted(keys) == sorted([*"0123456789", "back", "ok", ","])
    for key in page.having("data-key"):  # pavé toujours visible, sauf la virgule (centimes)
        assert ("hidden" in key) == (key["data-key"] == ",")
    assert "hidden" not in page.by_id("math-keys")
    assert page.by_id("math-progress")["aria-live"] == "polite"
    assert "Rejouer" in html and "Retour au tableau de bord" in html
    assert any(a.get("href") == "/dashboard" for tag, a in page.tags if tag == "a")
    assert html.index("js/api.js") < html.index("js/voice.js") < html.index("js/math_game.js")
    assert "chrono" not in html.lower()


def test_no_script_sends_a_player_id(app):
    # L'identité vient de la session : aucun script n'envoie d'identifiant de joueur.
    import os

    folder = os.path.join(app.static_folder, "js")
    assert sorted(os.listdir(folder)) == ["api.js", "dashboard.js", "login.js", "math_game.js", "voice.js"]
    for name in os.listdir(folder):
        with open(os.path.join(folder, name), encoding="utf-8") as handle:
            source = handle.read()
        assert "player_id" not in source and "PlayerId" not in source, name


def test_dashboard_has_no_language_game(client, player):
    assert "angues" not in client.get("/dashboard").get_data(as_text=True)
