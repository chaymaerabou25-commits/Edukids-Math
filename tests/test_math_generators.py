import random
import re
import zlib
from html.parser import HTMLParser
from pathlib import Path

import pytest

from app import models
from app.games.math_generators import (
    DIFFICULTIES,
    GAMES,
    GRADES,
    TOPICS_BY_GRADE,
    MathQuestion,
    _sub,
    format_euros,
    generate_question,
    pick_topic,
)
from app.services.answer_parser import parse_euros, parse_number

SAMPLES = 300
COMBOS = [(g, t, d) for g in GRADES for t in TOPICS_BY_GRADE[g] for d in DIFFICULTIES]
MONEY_TOPICS = {"cp-ce1": "monnaie-euros", "ce2-cm1": "monnaie-rendre", "cm2": "monnaie-centimes"}
DASHBOARD = Path(__file__).parent.parent / "app" / "templates" / "dashboard.html"


def sample(grade, topic, difficulty, salt=0) -> list[MathQuestion]:
    seed = zlib.crc32(f"{grade}|{topic}|{difficulty}|{salt}".encode())
    rng = random.Random(seed)
    return [generate_question(grade, topic, difficulty, rng) for _ in range(SAMPLES)]


def recompute(question: MathQuestion) -> int:
    """Recalcule la réponse à partir des opérandes, sans passer par le générateur."""
    kind, ops = question.kind, question.operands
    if kind == "add":
        return ops[0] + ops[1]
    if kind == "sub":
        return ops[0] - ops[1]
    if kind == "mul":
        return ops[0] * ops[1]
    if kind in ("div", "fraction"):
        assert ops[0] % ops[1] == 0, f"division non exacte : {ops}"
        return ops[0] // ops[1]
    if kind == "count":
        return sum(ops)
    if kind == "change":
        return ops[0] - sum(ops[1:])
    raise AssertionError(f"type inconnu : {kind}")


def numbers_in(text: str) -> set[str]:
    """Les nombres isolés d'un texte : « 12 » dans « 12 + 3 », mais pas dans « 120 »."""
    return set(re.findall(r"\d+(?:,\d+)?", text))


def answer_as_written(question: MathQuestion) -> set[str]:
    """Les écritures en chiffres de la réponse : 350 centimes -> 350, 3,50 ; 400 -> 400, 4, 4,00."""
    forms = {str(question.answer)}
    if question.unit == "cents":
        euros, cents = divmod(question.answer, 100)
        forms.add(f"{euros},{cents:02d}")
        if cents == 0:
            forms.add(str(euros))
        if euros == 0:
            forms.add(str(cents))
    return forms


def carries(a: int, b: int) -> bool:
    return a % 10 + b % 10 >= 10 or a // 10 % 10 + b // 10 % 10 >= 10


# --- Leçons -------------------------------------------------------------------------------
def test_grades_match_the_player_model():
    assert GRADES == models.GRADES
    assert tuple(TOPICS_BY_GRADE) == GRADES


def test_topics_are_the_lessons_of_the_dashboard():
    class Lessons(HTMLParser):
        def __init__(self):
            super().__init__()
            self.by_grade: dict[str, list[str]] = {}

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if "data-lesson" in attrs:
                self.by_grade.setdefault(attrs["data-grade"], []).append(attrs["data-lesson"])

    parser = Lessons()
    parser.feed(DASHBOARD.read_text(encoding="utf-8"))

    assert {grade: tuple(lessons) for grade, lessons in parser.by_grade.items()} == TOPICS_BY_GRADE
    assert sum(len(topics) for topics in TOPICS_BY_GRADE.values()) == 11


def test_topic_ids_are_unique_across_grades():
    every = [topic for topics in TOPICS_BY_GRADE.values() for topic in topics]
    assert len(every) == len(set(every)) == 11


# --- Propriétés ---------------------------------------------------------------------------
@pytest.mark.parametrize("grade, topic, difficulty", COMBOS)
def test_properties_over_300_reproducible_questions(grade, topic, difficulty):
    questions = sample(grade, topic, difficulty)
    assert questions == sample(grade, topic, difficulty)  # même graine, mêmes questions
    assert questions != sample(grade, topic, difficulty, salt=1)
    assert len({q.prompt for q in questions}) > 10  # de la variété

    money = topic.startswith("monnaie-")
    for q in questions:
        assert q.topic == topic, q
        assert q.answer == recompute(q), q
        assert isinstance(q.answer, int) and q.answer > 0, q
        assert all(isinstance(n, int) and n > 0 for n in q.operands), q
        assert q.prompt.strip() and q.spoken.strip(), q
        assert "€" not in q.spoken, q  # « euros » se lit, « € » non
        assert q.unit == ("cents" if money else "number"), q
        assert (q.kind in ("count", "change")) == money, q

        assert len(q.hints) == 2, q
        assert all(h.strip() for h in q.hints), q
        assert q.hints[0] != q.hints[1], q
        for hint in q.hints:
            assert not (numbers_in(hint) & answer_as_written(q)), (hint, q)


@pytest.mark.parametrize("grade, topic, difficulty", COMBOS)
def test_the_answer_as_a_child_would_say_it_is_understood(grade, topic, difficulty):
    for q in sample(grade, topic, difficulty)[:50]:
        if q.unit == "cents":
            assert parse_euros(format_euros(q.answer)) == q.answer
            assert parse_euros(format_euros(q.answer, spoken=True)) == q.answer
        else:
            assert parse_number(str(q.answer)) == q.answer
            assert parse_number(f"je pense que c'est {q.answer} !") == q.answer


# --- Contenu de chaque leçon --------------------------------------------------------------
@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_addition_20(difficulty):
    for q in sample("cp-ce1", "addition-20", difficulty):
        assert q.kind == "add" and q.answer <= 20, q
        assert "+" in q.prompt and "plus" in q.spoken, q


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_soustraction_20(difficulty):
    for q in sample("cp-ce1", "soustraction-20", difficulty):
        assert q.kind == "sub" and q.operands[0] <= 20, q
        assert "−" in q.prompt and "moins" in q.spoken, q


@pytest.mark.parametrize("difficulty, limit", [(1, 20), (2, 100), (3, 100)])
def test_addition_soustraction_100_stays_under_20_then_under_100(difficulty, limit):
    questions = sample("cp-ce1", "addition-soustraction-100", difficulty)
    assert {q.kind for q in questions} == {"add", "sub"}
    for q in questions:
        assert max(*q.operands, q.answer) < limit, q
    if difficulty > 1:
        assert any(max(q.operands) >= 20 for q in questions)


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_monnaie_euros_counts_coins_and_notes(difficulty):
    for q in sample("cp-ce1", "monnaie-euros", difficulty):
        assert q.kind == "count" and len(q.operands) >= 2, q
        assert all(value in (100, 200, 500, 1000, 2000) for value in q.operands), q
        assert q.answer % 100 == 0 and q.answer < 10000, q
        assert "pièce" in q.prompt or "billet" in q.prompt, q
        assert "rend" not in q.prompt, q  # on compte, on ne rend pas la monnaie


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_tables_from_2_to_10(difficulty):
    for q in sample("ce2-cm1", "tables", difficulty):
        a, b = q.operands
        assert q.kind == "mul" and 2 <= a <= 10 and 2 <= b <= 10, q


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_addition_retenue_always_carries(difficulty):
    for q in sample("ce2-cm1", "addition-retenue", difficulty):
        assert q.kind == "add" and carries(*q.operands), q
        assert min(q.operands) >= 10, q


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_monnaie_rendre_in_whole_euros_with_a_story(difficulty):
    for q in sample("ce2-cm1", "monnaie-rendre", difficulty):
        assert q.kind == "change", q
        assert all(n % 100 == 0 for n in q.operands) and q.answer % 100 == 0, q
        assert "tu achètes" in q.prompt and "rend" in q.prompt and "€" in q.prompt, q
        assert "euro" in q.spoken, q


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_multiplication_2_chiffres(difficulty):
    for q in sample("cm2", "multiplication-2-chiffres", difficulty):
        assert q.kind == "mul" and max(q.operands) >= 11, q


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_division_is_exact(difficulty):
    for q in sample("cm2", "division", difficulty):
        dividend, divisor = q.operands
        assert q.kind == "div" and divisor >= 2 and dividend % divisor == 0, q
        assert "÷" in q.prompt and "divisé par" in q.spoken, q


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_fractions_in_whole_numbers(difficulty):
    questions = sample("cm2", "fractions", difficulty)
    for q in questions:
        number, denominator = q.operands
        assert q.kind == "fraction" and denominator in (2, 3, 4, 5, 10), q
        assert number % denominator == 0, q
    spoken = " ".join(q.spoken for q in questions)
    assert "la moitié de" in spoken and "le quart de" in spoken


@pytest.mark.parametrize("difficulty", DIFFICULTIES)
def test_monnaie_centimes_gives_change_with_cents(difficulty):
    questions = sample("cm2", "monnaie-centimes", difficulty)
    for q in questions:
        assert q.kind == "change" and "rend" in q.prompt, q
        assert any(price % 100 for price in q.operands[1:]), q  # un prix avec des centimes
    assert any(q.answer % 100 for q in questions)


# --- pick_topic ---------------------------------------------------------------------------
@pytest.mark.parametrize("grade", GRADES)
def test_pick_topic(grade):
    rng = random.Random(3)
    eclair = {pick_topic(grade, "eclair", rng) for _ in range(200)}
    marchand = {pick_topic(grade, "marchand", rng) for _ in range(20)}

    assert marchand == {MONEY_TOPICS[grade]}
    assert eclair == set(TOPICS_BY_GRADE[grade]) - {MONEY_TOPICS[grade]}  # tous, hors monnaie
    for topic in eclair | marchand:
        assert generate_question(grade, topic, 1, rng).answer > 0


def test_pick_topic_is_reproducible_and_has_a_default_rng():
    picks = [pick_topic("cm2", "eclair", random.Random(5)) for _ in range(3)]
    assert len(set(picks)) == 1
    assert pick_topic("cm2", "eclair") in TOPICS_BY_GRADE["cm2"]
    assert GAMES == ("eclair", "marchand")


@pytest.mark.parametrize("args", [("6e", "eclair"), ("cm2", "quiz"), ("cm2", "calcul_eclair")])
def test_pick_topic_rejects_unknown_arguments(args):
    with pytest.raises(ValueError):
        pick_topic(*args)


# --- Cas particuliers ---------------------------------------------------------------------
def test_hint_is_replaced_when_it_would_give_the_answer():
    question = _sub("soustraction-20", 14, 7)  # « recule de 7 » donnerait la réponse
    assert question.answer == 7
    assert all("7" not in numbers_in(hint) for hint in question.hints)
    assert all(hint.strip() for hint in question.hints)
    assert "14" in question.hints[0]  # l'indice qui ne trahit rien est gardé


def test_default_rng_and_default_difficulty():
    question = generate_question("cp-ce1", "addition-soustraction-100")
    assert question.answer > 0 and max(question.operands) < 20


@pytest.mark.parametrize(
    "args",
    [
        ("6e", "tables", 1),  # niveau inconnu
        ("cm2", "quiz", 1),  # leçon inconnue
        ("cm2", "tables", 1),  # leçon d'un autre niveau
        ("cp-ce1", "division", 1),
        ("ce2-cm1", "monnaie-centimes", 1),
        ("cm2", "division", 0),
        ("cm2", "division", 4),
        ("cm2", "division", "1"),
    ],
)
def test_unknown_arguments_are_rejected(args):
    with pytest.raises(ValueError):
        generate_question(*args)


@pytest.mark.parametrize(
    "cents, written, spoken",
    [
        (350, "3,50 €", "3 euros 50"),
        (600, "6 €", "6 euros"),
        (100, "1 €", "1 euro"),
        (305, "3,05 €", "3 euros 5"),
        (50, "0,50 €", "50 centimes"),
        (1, "0,01 €", "1 centime"),
    ],
)
def test_format_euros(cents, written, spoken):
    assert format_euros(cents) == written
    assert format_euros(cents, spoken=True) == spoken
