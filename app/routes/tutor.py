from flask import Blueprint, current_app, jsonify, request

from app.auth import current_player, login_required
from app.extensions import limiter
from app.services.llm_service import clean_child_text

bp = Blueprint("tutor", __name__, url_prefix="/api/tutor")


def _player_context() -> dict:
    """Pseudo et niveau du joueur connecté : jamais lus dans le corps de la requête."""
    player = current_player()
    return {"nickname": player.nickname, "grade": player.grade}


@bp.post("/hello")
@limiter.limit(lambda: current_app.config["TUTOR_RATE_LIMIT"])
@login_required
def hello():
    """Kiko salue le joueur connecté."""
    reply = current_app.extensions["kiko_llm"].reply("hello", _player_context())
    return jsonify(reply.to_dict())


@bp.post("/talk")
@limiter.limit(lambda: current_app.config["TUTOR_RATE_LIMIT"])
@login_required
def talk():
    """Le joueur connecté parle à Kiko : `text` (obligatoire)."""
    data = request.get_json(silent=True)
    text = clean_child_text(data.get("text") if isinstance(data, dict) else None)
    if not text:
        return jsonify({"error": "Je n'ai rien entendu. Réessaie !"}), 400

    reply = current_app.extensions["kiko_llm"].reply(
        "chat", {**_player_context(), "child_text": text}
    )
    return jsonify(reply.to_dict())
