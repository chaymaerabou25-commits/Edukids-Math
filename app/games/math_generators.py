"""Générateur de questions de maths. Python pur : Gemini ne calcule jamais.

La question, la réponse et les indices sont produits ici, leçon par leçon (`topic`). Les
identifiants de leçons sont ceux du tableau de bord (`data-lesson` dans dashboard.html).
Les sommes d'argent sont toujours comptées en centimes (unit == "cents"), même quand les
prix sont en euros entiers.

    generate_question("cm2", "division", difficulty=2, rng=random.Random(1))
    pick_topic("cm2", "eclair", rng)   # une leçon du niveau, hors monnaie
    pick_topic("cm2", "marchand", rng) # la leçon de monnaie du niveau
"""

import random
import re
from dataclasses import dataclass
from typing import Callable, Literal

GRADES = ("cp-ce1", "ce2-cm1", "cm2")  # mêmes valeurs que app.models.GRADES
GAMES = ("eclair", "marchand")
DIFFICULTIES = (1, 2, 3)

# Mêmes identifiants, dans le même ordre, que les cartes de leçons du tableau de bord.
TOPICS_BY_GRADE: dict[str, tuple[str, ...]] = {
    "cp-ce1": ("addition-20", "soustraction-20", "addition-soustraction-100", "monnaie-euros"),
    "ce2-cm1": ("tables", "addition-retenue", "monnaie-rendre"),
    "cm2": ("multiplication-2-chiffres", "division", "fractions", "monnaie-centimes"),
}
_MONEY_PREFIX = "monnaie-"  # une leçon de monnaie par niveau : celle du jeu « Le marchand »

Unit = Literal["number", "cents"]


@dataclass(frozen=True)
class MathQuestion:
    topic: str  # identifiant de la leçon
    prompt: str  # texte affiché
    spoken: str  # texte lu à voix haute
    answer: int  # toujours > 0 ; en centimes si unit == "cents"
    unit: Unit
    hints: tuple[str, str]  # du plus vague au plus précis, sans la réponse
    # De quoi recalculer la réponse sans relire le texte :
    #   add (a, b) · sub (a, b) · mul (a, b) · div (dividende, diviseur)
    #   fraction (nombre, dénominateur) · count (valeur de chaque pièce ou billet) en centimes
    #   change (somme donnée, prix...) en centimes
    kind: str
    operands: tuple[int, ...]


# --- Argent ------------------------------------------------------------------------------
def format_euros(cents: int, spoken: bool = False) -> str:
    """350 -> « 3,50 € » (écrit) ou « 3 euros 50 » (lu à voix haute)."""
    euros, rest = divmod(cents, 100)
    if not spoken:
        return f"{euros},{rest:02d} €" if rest else f"{euros} €"
    if euros == 0:
        return f"{rest} centime" + ("s" if rest > 1 else "")
    word = "euro" if euros == 1 else "euros"
    return f"{euros} {word} {rest}" if rest else f"{euros} {word}"


# --- Indices : jamais la réponse ----------------------------------------------------------
_NUMBER_RE = re.compile(r"\d+(?:,\d+)?")


def _answer_forms(answer: int, unit: Unit) -> set[str]:
    """Toutes les écritures en chiffres sous lesquelles la réponse pourrait apparaître."""
    forms = {str(answer)}
    if unit == "cents":
        euros, rest = divmod(answer, 100)
        forms.add(f"{euros},{rest:02d}")
        if euros == 0:
            forms.add(str(rest))
        if rest == 0:
            forms.add(str(euros))
    return forms


def reveals_answer(hint: str, answer: int, unit: Unit) -> bool:
    return not _answer_forms(answer, unit).isdisjoint(_NUMBER_RE.findall(hint))


# Indices de secours, sans aucun chiffre : ils remplacent un indice calculé quand celui-ci
# contiendrait la réponse par coïncidence (14 − 7 : « recule de 7 » donnerait la réponse).
_FALLBACK_HINTS: dict[str, tuple[str, str]] = {
    "add": (
        "C'est une addition : le résultat est plus grand que les deux nombres.",
        "Pars du plus grand nombre et avance du plus petit, pas à pas.",
    ),
    "sub": (
        "C'est une soustraction : le résultat est plus petit que le premier nombre.",
        "Pars du premier nombre et recule pas à pas.",
    ),
    "mul": (
        "Une multiplication, c'est une addition répétée.",
        "Additionne le premier nombre autant de fois que le dit le second.",
    ),
    "div": (
        "Une division, c'est un partage en parts égales.",
        "Cherche dans la table du diviseur le nombre qui donne le dividende.",
    ),
    "fraction": (
        "C'est un partage en parts égales.",
        "Partage le nombre en parts égales et regarde la taille d'une seule part.",
    ),
    "count": (
        "Additionne la valeur de chaque pièce et de chaque billet.",
        "Commence par le plus grand billet ou la plus grande pièce, puis ajoute les autres un par un.",
    ),
    "change": (
        "Rendre la monnaie, c'est une soustraction : ce que tu donnes moins le prix.",
        "Pars du prix et avance jusqu'à la somme donnée : compte tes pas.",
    ),
}


def _question(
    topic: str,
    prompt: str,
    spoken: str,
    answer: int,
    unit: Unit,
    hints: tuple[str, str],
    kind: str,
    operands: tuple[int, ...],
) -> MathQuestion:
    if answer <= 0:
        raise AssertionError(f"Réponse négative ou nulle générée : {kind} {operands}")
    safe = tuple(
        fallback if reveals_answer(hint, answer, unit) else hint
        for hint, fallback in zip(hints, _FALLBACK_HINTS[kind])
    )
    return MathQuestion(topic, prompt, spoken, answer, unit, safe, kind, operands)


# --- Calcul pur --------------------------------------------------------------------------
def _add(topic: str, a: int, b: int) -> MathQuestion:
    big, small = max(a, b), min(a, b)
    if small < 10:
        precise = f"Pars de {big} et avance de {small}."
    elif big < 100:
        precise = (
            f"Ajoute d'abord les dizaines ({a // 10 * 10} + {b // 10 * 10}),"
            f" puis les unités ({a % 10} + {b % 10})."
        )
    else:
        precise = (
            f"Commence par les unités : {a % 10} + {b % 10}."
            " Au-dessus de 9, garde une retenue pour la colonne suivante."
        )
    return _question(
        topic,
        f"{a} + {b} = ?",
        f"Combien font {a} plus {b} ?",
        a + b,
        "number",
        (f"C'est une addition : le résultat est plus grand que {big}.", precise),
        "add",
        (a, b),
    )


def _sub(topic: str, a: int, b: int) -> MathQuestion:
    if b < 10 or a < 20:
        precise = f"Pars de {a} et recule de {b}."
    elif b % 10 == 0:
        precise = f"Enlève {b // 10} dizaine{'s' if b >= 20 else ''} à {a}."
    else:
        precise = f"Enlève d'abord {b // 10 * 10}, puis encore {b % 10}."
    return _question(
        topic,
        f"{a} − {b} = ?",
        f"Combien font {a} moins {b} ?",
        a - b,
        "number",
        (f"C'est une soustraction : le résultat est plus petit que {a}.", precise),
        "sub",
        (a, b),
    )


def _mul(topic: str, a: int, b: int) -> MathQuestion:
    if a <= 10 and b <= 10:  # tables
        vague = f"{a} × {b}, c'est {b} fois le nombre {a}."
        precise = f"{a} × {b - 1} = {a * (b - 1)}. Ajoute encore {a}."
    else:
        vague = "Coupe un des deux nombres en dizaines et en unités."
        if b >= 10:
            precise = f"Calcule {a} × {b // 10 * 10} et {a} × {b % 10}, puis additionne les deux."
        elif a % 10 == 0:
            precise = f"Calcule {a // 10} × {b}, puis ajoute un zéro à la fin."
        else:
            precise = f"Calcule {a // 10 * 10} × {b} et {a % 10} × {b}, puis additionne les deux."
    return _question(
        topic,
        f"{a} × {b} = ?",
        f"Combien font {a} fois {b} ?",
        a * b,
        "number",
        (vague, precise),
        "mul",
        (a, b),
    )


def _div(topic: str, divisor: int, quotient: int) -> MathQuestion:
    dividend = divisor * quotient  # division toujours exacte
    return _question(
        topic,
        f"{dividend} ÷ {divisor} = ?",
        f"Combien font {dividend} divisé par {divisor} ?",
        quotient,
        "number",
        (
            f"Cherche dans la table de {divisor} : quel nombre fois {divisor} donne {dividend} ?",
            f"{divisor} × {quotient - 1} = {divisor * (quotient - 1)}."
            f" Il reste encore {divisor} à partager.",
        ),
        "div",
        (dividend, divisor),
    )


_FRACTIONS = {
    2: ("la moitié", "Quelle est"),
    3: ("le tiers", "Quel est"),
    4: ("le quart", "Quel est"),
    5: ("le cinquième", "Quel est"),
    10: ("le dixième", "Quel est"),
}


def _fraction(topic: str, denominator: int, result: int) -> MathQuestion:
    number = denominator * result  # le résultat est toujours un entier
    name, ask = _FRACTIONS[denominator]
    return _question(
        topic,
        f"{name.capitalize()} de {number} = ?",
        f"{ask} {name} de {number} ?",
        result,
        "number",
        (
            f"{name.capitalize()}, c'est partager en {denominator} parts égales.",
            f"Cherche le nombre qui, multiplié par {denominator}, donne {number}.",
        ),
        "fraction",
        (number, denominator),
    )


# --- Monnaie : compter, puis rendre la monnaie -------------------------------------------------------
_PLACES = ("Au marché des étoiles", "Dans la boutique de la planète Zia", "À l'épicerie de la fusée")
_ITEMS = ("un ballon", "une sucette", "un cahier", "une peluche", "un livre", "une toupie")
_ITEMS_PLURAL = (("ballons", "chacun"), ("sucettes", "chacune"), ("cahiers", "chacun"), ("billes", "chacune"))


_PURSES = ("Dans ta tirelire", "Dans ta poche", "Dans ton porte-monnaie", "Sur la table")


def _count(topic: str, rng: random.Random, pieces: tuple[int, ...]) -> MathQuestion:
    """Compter des pièces et des billets. `pieces` : la valeur de chacun, en centimes."""
    pieces = tuple(sorted(pieces, reverse=True))
    values = sorted(set(pieces), reverse=True)

    def listing(spoken: bool) -> str:
        parts = []
        for value in values:
            n = pieces.count(value)
            note = value >= 500  # billets à partir de 5 €
            if n == 1:
                name = "un billet" if note else "une pièce"
            else:
                name = f"{n} billets" if note else f"{n} pièces"
            parts.append(f"{name} de {format_euros(value, spoken)}")
        return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " et " + parts[-1]

    if len(values) == 1:
        precise = f"C'est {len(pieces)} fois la même valeur : calcule {len(pieces)} × {format_euros(values[0])}."
    else:
        precise = f"Commence par le plus grand : {format_euros(values[0])}. Puis ajoute les autres un par un."

    place = rng.choice(_PURSES)
    return _question(
        topic,
        f"{place}, il y a {listing(False)}. Combien d'euros cela fait-il ?",
        f"{place}, il y a {listing(True)}. Combien d'euros cela fait-il ?",
        sum(pieces),
        "cents",
        (_FALLBACK_HINTS["count"][0], precise),
        "count",
        pieces,
    )


def _pick_note(rng: random.Random, notes: tuple[int, ...], total_cents: int) -> int:
    """Une somme donnée (en centimes) strictement supérieure au total : la monnaie est > 0."""
    return rng.choice([n * 100 for n in notes if n * 100 > total_cents])


def _change(
    topic: str, rng: random.Random, paid: int, prices: tuple[int, ...], quantity: bool = False
) -> MathQuestion:
    """`paid` et `prices` en centimes. `quantity` : plusieurs fois le même objet."""
    total = sum(prices)
    place = rng.choice(_PLACES)

    def story(spoken: bool) -> str:
        def money(cents: int) -> str:
            return format_euros(cents, spoken)

        if quantity:
            return f"tu achètes {len(prices)} {plural} à {money(prices[0])} {each}"
        return "tu achètes " + " et ".join(
            f"{item} à {money(price)}" for item, price in zip(items, prices)
        )

    if quantity:
        plural, each = rng.choice(_ITEMS_PLURAL)
        precise = (
            f"Calcule d'abord le total : {len(prices)} × {format_euros(prices[0])}."
            f" Puis enlève-le de {format_euros(paid)}."
        )
    else:
        items = rng.sample(_ITEMS, len(prices))
        if len(prices) > 1:
            precise = (
                "Calcule d'abord le total : "
                + " + ".join(format_euros(p) for p in prices)
                + f". Puis enlève-le de {format_euros(paid)}."
            )
        elif total % 100:
            next_euro = (total // 100 + 1) * 100
            precise = (
                f"Complète d'abord {format_euros(total)} jusqu'à {format_euros(next_euro)},"
                f" puis va jusqu'à {format_euros(paid)}."
            )
        else:
            precise = (
                f"Pars de {format_euros(total)} et avance jusqu'à {format_euros(paid)} :"
                " compte tes pas."
            )

    return _question(
        topic,
        f"{place}, {story(False)}. Tu donnes {format_euros(paid)}."
        " Combien le marchand te rend-il ?",
        f"{place}, {story(True)}. Tu donnes {format_euros(paid, True)}."
        " Combien le marchand te rend-il ?",
        paid - total,
        "cents",
        (_FALLBACK_HINTS["change"][0], precise),
        "change",
        (paid, *prices),
    )


# --- Un générateur par leçon --------------------------------------------------------------
Builder = Callable[[str, int, random.Random], MathQuestion]


# CP-CE1
def _addition_20(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    if difficulty == 1:  # jusqu'à 10
        a = rng.randint(1, 9)
        return _add(topic, a, rng.randint(1, 10 - a))
    if difficulty == 2:  # jusqu'à 20
        a = rng.randint(1, 19)
        return _add(topic, a, rng.randint(1, 20 - a))
    a = rng.randint(2, 9)  # passage de la dizaine : 8 + 5
    return _add(topic, a, rng.randint(11 - a, 9))


def _soustraction_20(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    if difficulty == 1:  # jusqu'à 10
        a = rng.randint(2, 10)
        return _sub(topic, a, rng.randint(1, a - 1))
    if difficulty == 2:  # jusqu'à 20
        a = rng.randint(2, 20)
        return _sub(topic, a, rng.randint(1, a - 1))
    a = rng.randint(11, 18)  # passage de la dizaine : 14 − 6
    return _sub(topic, a, rng.randint(a % 10 + 1, 9))


def _addition_soustraction_100(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    add = rng.random() < 0.5
    if difficulty == 1:  # sous 20
        if add:
            a = rng.randint(1, 18)
            return _add(topic, a, rng.randint(1, 19 - a))
        a = rng.randint(2, 19)
        return _sub(topic, a, rng.randint(1, a - 1))
    if difficulty == 2:  # sous 100, sans retenue
        if add:
            ta, ua = rng.randint(1, 8), rng.randint(0, 8)
            tb, ub = rng.randint(0, 9 - ta), rng.randint(1, 9 - ua)
            return _add(topic, ta * 10 + ua, tb * 10 + ub)
        ta, ua = rng.randint(1, 9), rng.randint(1, 9)
        tb, ub = rng.randint(0, ta), rng.randint(0, ua - 1)
        return _sub(topic, ta * 10 + ua, max(tb * 10 + ub, 1))
    if add:  # sous 100, retenues possibles
        a = rng.randint(11, 89)
        return _add(topic, a, rng.randint(2, 99 - a))
    a = rng.randint(21, 99)
    return _sub(topic, a, rng.randint(2, a - 1))


def _monnaie_euros(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    """Compter des pièces et des billets, en euros entiers, toujours sous 100 €."""
    values, (n_min, n_max) = {
        1: ((1, 2, 5), (2, 3)),
        2: ((1, 2, 5, 10), (3, 4)),
        3: ((1, 2, 5, 10, 20), (3, 5)),
    }[difficulty]
    while True:
        pieces = tuple(rng.choice(values) * 100 for _ in range(rng.randint(n_min, n_max)))
        if sum(pieces) < 100 * 100:
            return _count(topic, rng, pieces)


# CE2-CM1
def _tables(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    low, high = {1: (2, 5), 2: (2, 10), 3: (6, 10)}[difficulty]
    return _mul(topic, rng.randint(low, high), rng.randint(2, 10))


def _addition_retenue(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    if difficulty < 3:  # 2 chiffres, retenue sur les unités
        ua = rng.randint(1, 9)
        ub = rng.randint(10 - ua, 9)
        if difficulty == 1:  # résultat sous 100
            ta = rng.randint(1, 7)
            tb = rng.randint(1, 8 - ta)
        else:
            ta, tb = rng.randint(1, 8), rng.randint(1, 8)
        return _add(topic, ta * 10 + ua, tb * 10 + ub)
    while True:  # 3 chiffres, au moins une retenue
        a, b = rng.randint(100, 899), rng.randint(100, 899)
        if a % 10 + b % 10 >= 10 or a // 10 % 10 + b // 10 % 10 >= 10:
            return _add(topic, a, b)


def _monnaie_rendre(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    """Rendre la monnaie, en euros entiers."""
    if difficulty == 1:
        prices = (rng.randint(3, 19) * 100,)
        return _change(topic, rng, _pick_note(rng, (20, 50), prices[0]), prices)
    if difficulty == 2:
        prices = (rng.randint(3, 30) * 100, rng.randint(3, 30) * 100)
        return _change(topic, rng, _pick_note(rng, (20, 50, 100), sum(prices)), prices)
    prices = (rng.randint(3, 15) * 100,) * rng.randint(2, 5)
    return _change(topic, rng, _pick_note(rng, (20, 50, 100), sum(prices)), prices, quantity=True)


# CM2
def _multiplication_2_chiffres(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    (a_min, a_max), (b_min, b_max) = {
        1: ((11, 19), (2, 5)),
        2: ((12, 99), (3, 9)),
        3: ((11, 35), (11, 19)),
    }[difficulty]
    return _mul(topic, rng.randint(a_min, a_max), rng.randint(b_min, b_max))


def _division(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    (d_min, d_max), (q_min, q_max) = {
        1: ((2, 9), (2, 10)),
        2: ((2, 9), (11, 25)),
        3: ((6, 12), (12, 60)),
    }[difficulty]
    return _div(topic, rng.randint(d_min, d_max), rng.randint(q_min, q_max))


def _fractions(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    denominators, (r_min, r_max) = {
        1: ((2, 4), (2, 25)),
        2: ((2, 3, 4), (5, 50)),
        3: ((2, 3, 4, 5, 10), (10, 120)),
    }[difficulty]
    return _fraction(topic, rng.choice(denominators), rng.randint(r_min, r_max))


def _monnaie_centimes(topic: str, difficulty: int, rng: random.Random) -> MathQuestion:
    """Rendre la monnaie, avec des centimes."""
    if difficulty == 1:
        prices = (rng.randint(1, 9) * 100 + 50,)
        return _change(topic, rng, _pick_note(rng, (5, 10, 20), prices[0]), prices)
    if difficulty == 2:
        prices = (rng.randint(1, 18) * 100 + rng.randint(1, 9) * 10,)
        return _change(topic, rng, _pick_note(rng, (5, 10, 20), prices[0]), prices)
    prices = tuple(rng.randint(1, 15) * 100 + rng.randint(1, 19) * 5 for _ in range(2))
    return _change(topic, rng, _pick_note(rng, (10, 20, 50), sum(prices)), prices)


_BUILDERS: dict[str, Builder] = {
    "addition-20": _addition_20,
    "soustraction-20": _soustraction_20,
    "addition-soustraction-100": _addition_soustraction_100,
    "monnaie-euros": _monnaie_euros,
    "tables": _tables,
    "addition-retenue": _addition_retenue,
    "monnaie-rendre": _monnaie_rendre,
    "multiplication-2-chiffres": _multiplication_2_chiffres,
    "division": _division,
    "fractions": _fractions,
    "monnaie-centimes": _monnaie_centimes,
}


def _check_grade(grade: str) -> None:
    if grade not in TOPICS_BY_GRADE:
        raise ValueError(f"Niveau inconnu : {grade!r}")


def generate_question(
    grade: str, topic: str, difficulty: int = 1, rng: random.Random | None = None
) -> MathQuestion:
    """Une question de la leçon `topic`. `rng` (random.Random) rend le tirage reproductible.
    ValueError si la leçon n'appartient pas au niveau."""
    _check_grade(grade)
    if topic not in TOPICS_BY_GRADE[grade]:
        raise ValueError(f"La leçon {topic!r} n'est pas au programme du niveau {grade!r}")
    if difficulty not in DIFFICULTIES:
        raise ValueError(f"Difficulté inconnue : {difficulty!r}")
    return _BUILDERS[topic](topic, difficulty, rng or random.Random())


def pick_topic(grade: str, game: str, rng: random.Random | None = None) -> str:
    """La leçon d'une question de jeu : « eclair » tire une leçon du niveau hors monnaie,
    « marchand » prend la leçon de monnaie du niveau."""
    _check_grade(grade)
    if game not in GAMES:
        raise ValueError(f"Jeu inconnu : {game!r}")
    money = [t for t in TOPICS_BY_GRADE[grade] if t.startswith(_MONEY_PREFIX)]
    if game == "marchand":
        return money[0]
    others = [t for t in TOPICS_BY_GRADE[grade] if t not in money]
    return (rng or random.Random()).choice(others)
