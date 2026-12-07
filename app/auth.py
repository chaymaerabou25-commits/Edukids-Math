"""Session du joueur connecté.

Le cookie de session est signé mais lisible par le navigateur : il ne contient que le
`public_id` aléatoire du joueur, jamais l'id entier ni le code secret.
"""

from functools import wraps

from flask import jsonify, redirect, request, session

from app.extensions import db
from app.models import Player

_SESSION_KEY = "player"
LOGIN_PAGE = "/login"
NOT_LOGGED_IN = "Tu n'es pas connecté. Connecte-toi pour continuer."


# Le joueur est mémorisé pour la durée d'une requête, dans son environ : `flask.g` suit le
# contexte d'application, que les tests gardent ouvert d'une requête à l'autre.
_CACHE_KEY = "kiko.player"


def login_player(player: Player) -> None:
    session.clear()  # une nouvelle session à chaque connexion
    session[_SESSION_KEY] = player.public_id
    session.permanent = True  # durée de vie : PERMANENT_SESSION_LIFETIME (12 h)
    request.environ[_CACHE_KEY] = player


def logout_player() -> None:
    session.clear()
    request.environ[_CACHE_KEY] = None


def current_player() -> Player | None:
    """Le joueur de la session, ou None. Une session vers un joueur effacé est vidée."""
    if _CACHE_KEY not in request.environ:
        public_id = session.get(_SESSION_KEY)
        player = None
        if isinstance(public_id, str):
            player = db.session.execute(
                db.select(Player).filter_by(public_id=public_id)
            ).scalar_one_or_none()
        if player is None and _SESSION_KEY in session:
            session.clear()
        request.environ[_CACHE_KEY] = player
    return request.environ[_CACHE_KEY]


def login_required(view):
    """Sans session : 401 en JSON pour /api, redirection vers /login pour les pages."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_player() is None:
            if request.path.startswith("/api/"):
                return jsonify({"error": NOT_LOGGED_IN}), 401
            return redirect(LOGIN_PAGE)
        return view(*args, **kwargs)

    return wrapper
