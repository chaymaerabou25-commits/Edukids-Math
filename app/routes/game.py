"""Jeu de maths. La réponse attendue et les indices restent en base (GameQuestion) : le
navigateur ne reçoit que l'énoncé et un identifiant opaque, jusqu'à la révélation."""

from flask import Blueprint, current_app, jsonify, request

from app.auth import current_player, login_required
from app.extensions import db, limiter
from app.games import feedback
from app.games.math_generators import GAMES, TOPICS_BY_GRADE, generate_question, pick_topic
from app.models import Attempt, GameQuestion
from app.services.answer_parser import parse_euros, parse_number
from app.services.llm_service import clean_child_text

bp = Blueprint("game", __name__, url_prefix="/api/game/math")

LESSON = "lecon"  # valeur de GameQuestion.game pour une question de leçon


def _error(message: str, status: int):
    return jsonify({"error": message}), status


@bp.get("/question")
@limiter.limit(lambda: current_app.config["TUTOR_RATE_LIMIT"])
@login_required
def question():
    """Crée une question au niveau du joueur connecté : `?game=eclair|marchand` ou
    `?lesson=<leçon du niveau>`. Ne renvoie ni la réponse ni les indices."""
    game = request.args.get("game")
    lesson = request.args.get("lesson")
    player = current_player()

    if (game is None) == (lesson is None):  # ni l'un ni l'autre, ou les deux
        return _error(feedback.BAD_CHOICE, 400)
    if lesson is not None:
        if lesson not in TOPICS_BY_GRADE[player.grade]:
            return _error(feedback.BAD_LESSON, 400)
        game, topic = LESSON, lesson
    elif game in GAMES:
        topic = pick_topic(player.grade, game)
    else:
        return _error(feedback.BAD_CHOICE, 400)

    generated = generate_question(player.grade, topic, difficulty=1)
    row = GameQuestion(
        player_id=player.id,
        game=game,
        topic=topic,
        prompt=generated.prompt,
        expected=str(generated.answer),
        unit=generated.unit,
        hint1=generated.hints[0],
        hint2=generated.hints[1],
    )
    db.session.add(row)
    db.session.commit()
    # `unit` ("number" ou "cents") ne dit rien de la réponse : il sert à afficher « € ».
    return jsonify(
        {
            "question_id": row.token,
            "prompt": generated.prompt,
            "spoken": generated.spoken,
            "unit": generated.unit,
        }
    )


@bp.post("/answer")
@limiter.limit(lambda: current_app.config["TUTOR_RATE_LIMIT"])
@login_required
def answer():
    """Vérifie une réponse en Python. Gemini ne sert qu'à reformuler l'indice d'une erreur."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}

    player = current_player()
    token = data.get("question_id")
    row = None
    if isinstance(token, str) and token:
        row = db.session.execute(
            db.select(GameQuestion).filter_by(token=token, player_id=player.id)
        ).scalar_one_or_none()
    if row is None:
        return _error(feedback.NOT_FOUND, 404)
    if row.solved:
        return _error(feedback.ALREADY_DONE, 409)

    expected = int(row.expected)
    text = clean_child_text(data.get("text"))
    given = (parse_euros if row.unit == "cents" else parse_number)(text)

    if given is None:
        message, emoji = feedback.UNCLEAR
        return jsonify({"status": "unclear", "message": message, "emoji": emoji})

    correct = given == expected
    db.session.add(
        Attempt(
            player_id=player.id,
            game=row.game,
            topic=row.topic or None,
            expected=row.expected,
            given=str(given),
            correct=correct,
        )
    )

    if correct:
        row.solved = True
        db.session.commit()
        message, emoji = feedback.correct(player.nickname)
        return jsonify({"status": "correct", "message": message, "emoji": emoji})

    row.errors += 1
    if row.errors >= feedback.MAX_ERRORS:
        row.solved = True
        db.session.commit()
        message, emoji = feedback.revealed(expected, row.unit)
        return jsonify(
            {
                "status": "revealed",
                "message": message,
                "emoji": emoji,
                "answer": expected,
                "answer_text": feedback.answer_text(expected, row.unit),
            }
        )

    errors = row.errors
    local_hint = row.hint1 if errors == 1 else row.hint2
    # La réponse attendue ne part jamais vers Gemini : seulement l'énoncé, ce que l'enfant
    # a répondu (reconstruit à partir du nombre compris) et l'indice calculé en Python.
    context = {
        "nickname": player.nickname,
        "grade": player.grade,
        "question": row.prompt,
        "given": feedback.given_text(given, row.unit),
        "errors": errors,
        "hint_to_rephrase": local_hint,
    }
    unit = row.unit
    db.session.commit()  # rien ne reste ouvert en base pendant l'appel réseau

    reply = current_app.extensions["kiko_llm"].reply("incorrect", context)
    message, hint = reply.message, reply.hint
    if feedback.reveals_answer(message, expected, unit):
        message, hint = local_hint, ""  # Gemini a laissé passer la réponse : indice local brut
    elif not hint or feedback.reveals_answer(hint, expected, unit):
        hint = local_hint
    return jsonify(
        {
            "status": "incorrect",
            "message": message,
            "hint": hint,
            "emoji": reply.emoji or feedback.INCORRECT_EMOJI,
            "source": reply.source,
            "errors": errors,
            "attempts_left": feedback.MAX_ERRORS - errors,
        }
    )
