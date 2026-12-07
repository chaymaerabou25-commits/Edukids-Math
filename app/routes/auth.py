"""Comptes joueurs : pseudo + code secret à 4 chiffres. Messages en langage d'enfant.

Le code n'est jamais stocké, journalisé ni renvoyé en clair : seul son hash (werkzeug) va
en base.
"""

import re
import unicodedata

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth import current_player, login_player, login_required, logout_player
from app.extensions import db, limiter
from app.models import AVATARS, GRADES, Player

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Lettres (accents inclus), chiffres, espace, tiret, souligné. Pas de < > { } : le pseudo
# est réutilisé dans les prompts.
_NICKNAME_RE = re.compile(r"^[\w \-]{2,20}$")
_PIN_RE = re.compile(r"^[0-9]{4}$")

BAD_NICKNAME = "Ton pseudo doit avoir entre 2 et 20 lettres ou chiffres, sans signes bizarres."
BAD_PIN = "Ton code secret doit avoir exactement 4 chiffres."
BAD_AVATAR = "Choisis ton avatar !"
BAD_GRADE = "Choisis ta classe !"
NICKNAME_TAKEN = "Ce pseudo existe déjà, choisis-en un autre."
BAD_LOGIN = "Pseudo ou code incorrect."
WRONG_PIN = "Ce n'est pas le bon code secret."

_dummy_hash: str | None = None


def _error(message: str, status: int):
    return jsonify({"error": message}), status


def _json_body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _nickname(data: dict) -> str:
    value = data.get("nickname")
    return unicodedata.normalize("NFC", value).strip() if isinstance(value, str) else ""


def nickname_key(nickname: str) -> str:
    """Forme de comparaison du pseudo : « Léa », « léa » et « LÉA » donnent la même clé."""
    return unicodedata.normalize("NFC", nickname).strip().casefold()


def _valid_pin(pin) -> bool:
    return isinstance(pin, str) and bool(_PIN_RE.match(pin))


def _pin_matches(pin_hash: str | None, pin) -> bool:
    """Compare toujours contre un hash, même pour un pseudo inconnu : le temps de réponse
    ne dit pas si le pseudo existe."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = generate_password_hash("pas-un-code")
    matches = check_password_hash(pin_hash or _dummy_hash, pin if isinstance(pin, str) else "")
    return matches and pin_hash is not None and _valid_pin(pin)


def _login_limit_key() -> str:
    return "login:" + nickname_key(_nickname(_json_body()))[:40]


@bp.post("/register")
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT_IP"])
def register():
    data = _json_body()
    nickname = _nickname(data)
    key = nickname_key(nickname)

    if not _NICKNAME_RE.match(nickname) or len(key) > 20:
        return _error(BAD_NICKNAME, 400)
    if not _valid_pin(data.get("pin")):
        return _error(BAD_PIN, 400)
    if data.get("avatar") not in AVATARS:
        return _error(BAD_AVATAR, 400)
    if data.get("grade") not in GRADES:
        return _error(BAD_GRADE, 400)

    taken = db.session.execute(db.select(Player.id).filter_by(nickname_key=key)).first()
    if taken:
        return _error(NICKNAME_TAKEN, 409)

    player = Player(
        nickname=nickname,
        nickname_key=key,
        pin_hash=generate_password_hash(data["pin"], method=current_app.config["PIN_HASH_METHOD"]),
        avatar=data["avatar"],
        grade=data["grade"],
    )
    db.session.add(player)
    try:
        db.session.commit()
    except IntegrityError:  # deux inscriptions du même pseudo au même moment
        db.session.rollback()
        return _error(NICKNAME_TAKEN, 409)

    login_player(player)
    return jsonify(player.to_dict()), 201


@bp.post("/login")
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT_IP"])
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT_NICKNAME"], key_func=_login_limit_key)
def login():
    data = _json_body()
    key = nickname_key(_nickname(data))
    player = None
    if key:
        player = db.session.execute(
            db.select(Player).filter_by(nickname_key=key)
        ).scalar_one_or_none()

    # Même message et même travail pour un pseudo inconnu et pour un mauvais code.
    if not _pin_matches(player.pin_hash if player else None, data.get("pin")):
        return _error(BAD_LOGIN, 401)

    login_player(player)
    return jsonify(player.to_dict())


@bp.post("/logout")
def logout():
    logout_player()
    return "", 204


@bp.get("/me")
@login_required
def me():
    return jsonify(current_player().to_dict())


@bp.delete("/me")
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT_IP"])
@login_required
def delete_me():
    """Effacement des données de l'enfant (RGPD) : la base supprime aussi sa progression."""
    player = current_player()
    if not _pin_matches(player.pin_hash, _json_body().get("pin")):
        return _error(WRONG_PIN, 403)
    db.session.delete(player)
    db.session.commit()
    logout_player()
    return "", 204
