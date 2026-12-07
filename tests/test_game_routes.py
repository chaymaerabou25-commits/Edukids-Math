import json

import pytest

from app.extensions import db
from app.games import feedback
from app.games.math_generators import TOPICS_BY_GRADE
from app.models import Attempt, GameQuestion, Player
from app.services.llm_service import KikoReply
from tests.conftest import PIN


class StubLLM:
    """Remplace Gemini : note chaque appel et renvoie la réponse préparée."""

    configured = True

    def __init__(self, message="Presque ! Regarde bien.", hint="Compte sur tes doigts."):
        self.calls = []
        self.message = message
        self.hint = hint

    def reply(self, situation, context=None):
        self.calls.append((situation, context))
        return KikoReply(self.message, "💪", self.hint, 1, "gemini")


@pytest.fixture
def llm(app):
    stub = StubLLM()
    app.extensions["kiko_llm"] = stub
    return stub


def ask(client, player, game="eclair", lesson=None):
    query = f"lesson={lesson}" if lesson else f"game={game}"
    response = client.get(f"/api/game/math/question?{query}")
    assert response.status_code == 200
    return response.get_json()


def row_of(question) -> GameQuestion:
    return db.session.execute(
        db.select(GameQuestion).filter_by(token=question["question_id"])
    ).scalar_one()


def answer(client, player, question, text):
    return client.post(
        "/api/game/math/answer",
        json={"question_id": question["question_id"], "text": text},
    )


def wrong(question) -> str:
    return str(int(row_of(question).expected) + 1)


def attempts() -> list[Attempt]:
    return list(db.session.execute(db.select(Attempt).order_by(Attempt.id)).scalars())


# --- GET /question ----------------------------------------------------------------------
@pytest.mark.parametrize("game", ["eclair", "marchand"])
def test_question_never_exposes_the_answer_or_the_hints(client, player, game):
    body = ask(client, player, game)
    row = row_of(body)
    mode = game

    # unit ("number" ou "cents") ne dit rien de la réponse : il sert à afficher « € ».
    assert set(body) == {"question_id", "prompt", "spoken", "unit"}
    assert body["prompt"] == row.prompt and body["spoken"]
    assert row.topic in TOPICS_BY_GRADE["ce2-cm1"]
    assert (row.topic == "monnaie-rendre") == (game == "marchand")
    assert len(body["question_id"]) == 32
    assert body["question_id"] != str(row.id)  # jeton opaque, pas l'id entier
    for secret in (row.hint1, row.hint2):
        assert secret not in json.dumps(body, ensure_ascii=False)
    assert "expected" not in body and "answer" not in body and "hints" not in body
    assert "player_id" not in body

    assert row.game == game and row.errors == 0 and row.solved is False
    assert int(row.expected) > 0
    assert row.unit == ("cents" if mode == "marchand" else "number")


def test_question_uses_the_player_grade(client, player):
    # Le joueur de test est en ce2-cm1 : « Calcul éclair » tire ses leçons hors monnaie
    # (tables, additions avec retenue), jamais celles d'un autre niveau.
    signs = set()
    for _ in range(40):
        prompt = row_of(ask(client, player)).prompt
        assert ("×" in prompt) != ("+" in prompt), prompt
        assert "÷" not in prompt and "−" not in prompt and "€" not in prompt, prompt
        signs.add("×" if "×" in prompt else "+")
    assert signs == {"×", "+"}
    # « Le marchand » : la leçon de monnaie du niveau, en euros entiers.
    assert "rend" in row_of(ask(client, player, "marchand")).prompt


@pytest.mark.parametrize("lesson", TOPICS_BY_GRADE["ce2-cm1"])
def test_question_for_a_lesson_of_the_player_grade(client, player, lesson):
    body = ask(client, player, lesson=lesson)
    row = row_of(body)

    assert set(body) == {"question_id", "prompt", "spoken", "unit"}
    assert row.game == "lecon" and row.topic == lesson
    assert row.unit == ("cents" if lesson.startswith("monnaie-") else "number")


@pytest.mark.parametrize(
    "query",
    [
        "",  # ni jeu ni leçon
        "game=quiz",
        "game=calcul_eclair",  # ancien nom
        "game=lecon",
        "mode=eclair",  # ancien paramètre
        "lesson=quiz",
        "lesson=",
        "lesson=division",  # leçon de CM2, le joueur est en CE2-CM1
        "lesson=addition-20",  # leçon de CP-CE1
        "game=eclair&lesson=tables",  # les deux à la fois
        "game=eclair&player_id=1&lesson=tables",
    ],
)
def test_question_with_invalid_parameters(client, player, query):
    response = client.get(f"/api/game/math/question?{query}")
    assert response.status_code == 400
    assert response.get_json()["error"]
    assert db.session.execute(db.select(GameQuestion)).first() is None


def test_question_needs_a_session(app, client, player):
    anonymous = app.test_client()
    assert anonymous.get("/api/game/math/question?game=eclair").status_code == 401
    assert anonymous.get("/api/game/math/question?lesson=tables").status_code == 401
    assert db.session.execute(db.select(GameQuestion)).first() is None


def test_player_id_in_the_request_is_ignored(app, client, player, llm):
    tom = app.test_client().post(
        "/api/auth/register",
        json={"nickname": "Tom", "pin": "1357", "avatar": "cat", "grade": "cm2"},
    ).get_json()

    body = client.get(f"/api/game/math/question?game=eclair&player_id={tom['id']}").get_json()
    row = row_of(body)
    lea = db.session.execute(db.select(Player).filter_by(nickname="Léa")).scalar_one()
    assert row.player_id == lea.id and row.topic in TOPICS_BY_GRADE["ce2-cm1"]

    client.post(
        "/api/game/math/answer",
        json={"question_id": body["question_id"], "text": row.expected, "player_id": tom["id"]},
    )
    assert [a.player_id for a in attempts()] == [lea.id]


# --- POST /answer -----------------------------------------------------------------------
def test_correct_answer_is_local_and_never_calls_gemini(client, player, llm):
    question = ask(client, player)
    row = row_of(question)

    response = answer(client, player, question, f"je pense que c'est {row.expected} !")

    body = response.get_json()
    assert response.status_code == 200
    assert body["status"] == "correct"
    assert "Léa" in body["message"]  # pseudo du joueur
    assert "answer" not in body
    assert llm.calls == []
    assert row.solved is True and row.errors == 0
    assert [(a.correct, a.given, a.expected, a.game, a.topic) for a in attempts()] == [
        (True, row.expected, row.expected, "eclair", row.topic)
    ]


def test_correct_answer_spoken_in_words(client, player, llm):
    row = GameQuestion(
        player_id=db.session.execute(db.select(Player)).scalar_one().id,
        game="eclair", topic="tables", prompt="9 × 8 = ?", expected="72", unit="number",
        hint1="indice un", hint2="indice deux",
    )  # fmt: skip
    db.session.add(row)
    db.session.commit()

    response = answer(client, player, {"question_id": row.token}, "Soixante-douze !")
    assert response.get_json()["status"] == "correct"


def test_first_error_calls_gemini_once_without_the_expected_answer(client, player, llm):
    question = ask(client, player)
    row = row_of(question)
    given = wrong(question)

    response = answer(client, player, question, f"euh {given}")

    body = response.get_json()
    assert body["status"] == "incorrect"
    assert body["message"] == llm.message and body["hint"] == llm.hint
    assert body["errors"] == 1 and body["attempts_left"] == 2
    assert "answer" not in body

    assert len(llm.calls) == 1
    situation, context = llm.calls[0]
    assert situation == "incorrect"
    assert context == {
        "nickname": "Léa",
        "grade": "ce2-cm1",
        "question": row.prompt,
        "given": given,  # le nombre compris, pas « euh ... »
        "errors": 1,
        "hint_to_rephrase": row.hint1,
    }
    assert "expected" not in context
    assert not feedback.reveals_answer(
        json.dumps(context, ensure_ascii=False).replace(row.prompt, ""), int(row.expected), "number"
    )
    assert row.errors == 1 and row.solved is False
    assert [(a.correct, a.given, a.topic) for a in attempts()] == [(False, given, row.topic)]


def test_second_error_uses_the_second_hint(client, player, llm):
    question = ask(client, player)
    row = row_of(question)
    answer(client, player, question, wrong(question))
    body = answer(client, player, question, wrong(question)).get_json()

    assert body["status"] == "incorrect" and body["errors"] == 2 and body["attempts_left"] == 1
    assert len(llm.calls) == 2
    assert llm.calls[1][1]["hint_to_rephrase"] == row.hint2
    assert llm.calls[1][1]["errors"] == 2


def test_third_error_reveals_the_answer_without_gemini(client, player, llm):
    question = ask(client, player)
    row = row_of(question)
    for _ in range(2):
        body = answer(client, player, question, wrong(question)).get_json()
        assert "answer" not in body and "answer_text" not in body
        shown = f"{body['message']} {body['hint']}"
        assert not feedback.reveals_answer(shown, int(row.expected), row.unit)

    body = answer(client, player, question, wrong(question)).get_json()

    assert body["status"] == "revealed"
    assert body["answer"] == int(row.expected) and body["answer_text"] == row.expected
    assert row.expected in body["message"]
    assert len(llm.calls) == 2  # les deux premières erreurs seulement
    assert row.solved is True and row.errors == 3
    assert [a.correct for a in attempts()] == [False, False, False]


@pytest.mark.parametrize("text", ["je ne sais pas", "", "   ", "3 ou 4", None, "<>"])
def test_unclear_text_costs_nothing(client, player, llm, text):
    question = ask(client, player)

    body = answer(client, player, question, text).get_json()

    assert body == {"status": "unclear", "message": feedback.UNCLEAR[0], "emoji": feedback.UNCLEAR[1]}
    assert "Je n'ai pas bien compris, tu peux répéter ?" == body["message"]
    assert llm.calls == []
    assert attempts() == []
    row = row_of(question)
    assert row.errors == 0 and row.solved is False


def test_question_of_another_player_is_not_found(app, client, player, llm):
    tom = app.test_client()  # un autre navigateur, connecté avec un autre compte
    other = tom.post(
        "/api/auth/register",
        json={"nickname": "Tom", "pin": "1357", "avatar": "cat", "grade": "cm2"},
    ).get_json()
    question = ask(client, player)
    expected = row_of(question).expected

    assert answer(tom, other, question, expected).status_code == 404
    assert answer(app.test_client(), None, question, expected).status_code == 401  # sans session
    assert answer(client, player, {"question_id": "0" * 32}, expected).status_code == 404
    assert answer(client, player, {"question_id": None}, expected).status_code == 404
    assert row_of(question).solved is False and attempts() == [] and llm.calls == []


def test_answering_twice_is_a_conflict(client, player, llm):
    question = ask(client, player)
    expected = row_of(question).expected
    assert answer(client, player, question, expected).status_code == 200

    again = answer(client, player, question, expected)
    assert again.status_code == 409 and "error" in again.get_json()
    assert len(attempts()) == 1

    revealed = ask(client, player)
    for _ in range(3):
        answer(client, player, revealed, wrong(revealed))
    assert answer(client, player, revealed, "1").status_code == 409


def test_gemini_message_containing_the_answer_is_replaced_by_the_local_hint(client, player, llm):
    question = ask(client, player)
    row = row_of(question)
    llm.message = f"Presque ! La réponse est {row.expected}."
    llm.hint = "Peu importe."

    body = answer(client, player, question, wrong(question)).get_json()

    assert body["status"] == "incorrect"
    assert body["message"] == row.hint1 and body["hint"] == ""
    assert row.expected not in json.dumps(body, ensure_ascii=False).replace(row.hint1, "")


def test_gemini_hint_containing_the_answer_is_replaced_by_the_local_hint(client, player, llm):
    question = ask(client, player)
    row = row_of(question)
    llm.hint = f"Pense à {row.expected} !"

    body = answer(client, player, question, wrong(question)).get_json()

    assert body["message"] == llm.message  # le message, lui, était sain
    assert body["hint"] == row.hint1


def test_gemini_answer_written_in_words_is_also_replaced(client, player, llm):
    row = GameQuestion(
        player_id=db.session.execute(db.select(Player)).scalar_one().id,
        game="eclair", topic="tables", prompt="6 × 2 = ?", expected="12", unit="number",
        hint1="Additionne deux fois le nombre 6.", hint2="indice deux",
    )  # fmt: skip
    db.session.add(row)
    db.session.commit()
    llm.message = "Presque ! C'est douze, voyons."

    body = answer(client, player, {"question_id": row.token}, "13").get_json()
    assert body["message"] == row.hint1


def test_empty_gemini_hint_falls_back_to_the_local_hint(client, player, llm):
    question = ask(client, player)
    llm.hint = ""
    body = answer(client, player, question, wrong(question)).get_json()
    assert body["hint"] == row_of(question).hint1


def test_without_api_key_the_game_still_gives_a_hint(client, player):
    question = ask(client, player)
    body = answer(client, player, question, wrong(question)).get_json()
    assert body["status"] == "incorrect" and body["source"] == "fallback"
    assert body["hint"] == row_of(question).hint1


def test_lesson_question_follows_the_same_rules(client, player, llm):
    question = ask(client, player, lesson="tables")
    row = row_of(question)

    assert answer(client, player, question, "je ne sais pas").get_json()["status"] == "unclear"
    body = answer(client, player, question, wrong(question)).get_json()
    assert body["status"] == "incorrect" and "answer" not in body
    assert llm.calls[0][1]["question"] == row.prompt
    assert answer(client, player, question, row.expected).get_json()["status"] == "correct"
    assert [(a.game, a.topic, a.correct) for a in attempts()] == [
        ("lecon", "tables", False),
        ("lecon", "tables", True),
    ]


def test_marchand_answers_are_understood_in_euros(client, player, llm):
    question = ask(client, player, "marchand")
    row = row_of(question)
    euros = int(row.expected) // 100  # ce2-cm1 : euros entiers

    body = answer(client, player, question, f"{euros + 1} euros").get_json()
    assert body["status"] == "incorrect"
    assert llm.calls[0][1]["given"] == f"{euros + 1} €"

    assert answer(client, player, question, f"{euros} euros").get_json()["status"] == "correct"


def test_reveals_answer_helper():
    assert feedback.reveals_answer("C'est 12 !", 12, "number")
    assert feedback.reveals_answer("C'est douze.", 12, "number")
    assert not feedback.reveals_answer("Pars de 120 et recule de 2.", 12, "number")
    assert not feedback.reveals_answer("Encore un petit effort, une idée ?", 1, "number")
    assert feedback.reveals_answer("Il te rend 3,50 €.", 350, "cents")
    assert feedback.reveals_answer("Il te rend trois euros cinquante.", 350, "cents")
    assert feedback.reveals_answer("Il te rend 4 euros.", 400, "cents")
    assert not feedback.reveals_answer("Pars de 6 € et avance jusqu'à 10 €.", 400, "cents")
    assert not feedback.reveals_answer("", 5, "number")


def test_deleting_the_player_deletes_their_questions(client, player):
    ask(client, player)
    assert client.delete("/api/auth/me", json={"pin": PIN}).status_code == 204
    assert db.session.execute(db.select(GameQuestion)).first() is None
