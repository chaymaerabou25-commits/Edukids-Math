"""Comprend la réponse d'un enfant, dite ou écrite : « 13 », « treize », « c'est 13 ! ».

Python pur, sans IA. Majuscules, accents et ponctuation sont ignorés. Les deux fonctions
renvoient None s'il n'y a aucun nombre, ou plusieurs nombres différents (« 3 ou 4 »).

« un » et « une » sont aussi des articles : seuls, ils valent 1 ; à côté d'un autre nombre
(« c'est un douze »), ils sont ignorés.
"""

import re
import unicodedata

_UNITS = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8, "neuf": 9,
}  # fmt: skip
_TEENS = {"dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16}
_TENS = {
    "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
    "septante": 70, "huitante": 80, "octante": 80, "nonante": 90,
}  # fmt: skip
_ARTICLES = ("un", "une")

# « 1 000 », « 12.500 » (séparateur de milliers) avant les nombres simples.
_TOKEN_RE = re.compile(r"\d{1,3}(?:[   .]\d{3})+(?!\d)|\d+|[a-z]+")
# « 3,50 », « 3.5 », suivi ou non de « € » / « euros ».
_DECIMAL_RE = re.compile(r"(\d+)[.,](\d{1,2})(?!\d)\s*(?:€|euros?\b)?")

Tokens = list[str]
Parsed = tuple[int, int] | None  # (valeur, indice du jeton suivant)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")  # accents
    return text.replace("€", " euros ")


def _tokens(text: str) -> Tokens:
    return _TOKEN_RE.findall(text)


# --- Nombres en lettres --------------------------------------------------------------------
def _below_20(t: Tokens, i: int) -> Parsed:
    """1 à 19 (« dix-sept » arrive en deux jetons)."""
    if i >= len(t):
        return None
    token = t[i]
    if token == "dix":
        if i + 1 < len(t) and t[i + 1] in ("sept", "huit", "neuf"):
            return 10 + _UNITS[t[i + 1]], i + 2
        return 10, i + 1
    if token in _TEENS:
        return _TEENS[token], i + 1
    if token in _UNITS:
        return _UNITS[token], i + 1
    return None


def _below_100(t: Tokens, i: int) -> Parsed:
    if i >= len(t):
        return None
    token = t[i]
    if token == "zero":
        return 0, i + 1
    if token == "quatre" and i + 1 < len(t) and t[i + 1] in ("vingt", "vingts"):
        rest = _below_20(t, i + 2)  # quatre-vingt-douze, quatre-vingt-dix-sept
        return (80 + rest[0], rest[1]) if rest else (80, i + 2)
    if token in _TENS:
        value, j = _TENS[token], i + 1
        if j + 1 < len(t) and t[j] == "et":
            if t[j + 1] in _ARTICLES:  # vingt et un
                return value + 1, j + 2
            if t[j + 1] == "onze" and value == 60:  # soixante et onze
                return 71, j + 2
        if value == 60:  # soixante-dix, soixante-dix-sept, soixante-douze
            rest = _below_20(t, j)
            return (60 + rest[0], rest[1]) if rest else (60, j)
        if j < len(t) and t[j] in _UNITS:
            return value + _UNITS[t[j]], j + 1
        return value, j
    return _below_20(t, i)


def _below_1000(t: Tokens, i: int) -> Parsed:
    if i >= len(t):
        return None
    if t[i] in ("cent", "cents"):
        rest = _below_100(t, i + 1)
        return (100 + rest[0], rest[1]) if rest else (100, i + 1)
    head = _below_100(t, i)
    if head is None:
        return None
    value, j = head
    if 2 <= value <= 9 and j < len(t) and t[j] in ("cent", "cents"):  # trois cents, deux cent dix
        rest = _below_100(t, j + 1)
        return (value * 100 + rest[0], rest[1]) if rest else (value * 100, j + 1)
    return value, j


def _word_number(t: Tokens, i: int) -> Parsed:
    if t[i] == "mille":
        rest = _below_1000(t, i + 1)
        return (1000 + rest[0], rest[1]) if rest else (1000, i + 1)
    head = _below_1000(t, i)
    if head is None:
        return None
    value, j = head
    if 2 <= value <= 999 and j < len(t) and t[j] == "mille":  # deux mille trois cents
        rest = _below_1000(t, j + 1)
        return (value * 1000 + rest[0], rest[1]) if rest else (value * 1000, j + 1)
    return value, j


def _items(tokens: Tokens) -> list[tuple[str, int, bool]]:
    """Suite de ("num", valeur, est_un_article), ("euro", 0, False) et ("cent", 0, False)."""
    items: list[tuple[str, int, bool]] = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token[0].isdigit():
            items.append(("num", int(re.sub(r"\D", "", token)), False))
            i += 1
            continue
        if token in ("euro", "euros"):
            items.append(("euro", 0, False))
        elif token in ("centime", "centimes"):
            items.append(("cent", 0, False))
        else:
            parsed = _word_number(tokens, i)
            if parsed is not None:
                value, j = parsed
                items.append(("num", value, j == i + 1 and token in _ARTICLES))
                i = j
                continue
        i += 1
    return items


def _single(strong: list[int], weak: list[int]) -> int | None:
    """La valeur s'il n'y en a qu'une. Les articles ne comptent que s'il n'y a rien d'autre."""
    values = set(strong or weak)
    return values.pop() if len(values) == 1 else None


def numbers_in(text: str) -> set[int]:
    """Tous les nombres de `text`, en chiffres ou en lettres. Les articles « un »/« une »
    isolés ne comptent pas : sert à repérer une réponse cachée dans une phrase."""
    if not isinstance(text, str):
        return set()
    return {
        value
        for kind, value, article in _items(_tokens(_normalize(text)))
        if kind == "num" and not article
    }


def parse_number(text: str) -> int | None:
    """Le nombre entier contenu dans `text`, en chiffres ou en lettres."""
    if not isinstance(text, str):
        return None
    numbers = [item for item in _items(_tokens(_normalize(text))) if item[0] == "num"]
    return _single(
        [value for _, value, article in numbers if not article],
        [value for _, value, article in numbers if article],
    )


def parse_euros(text: str) -> int | None:
    """La somme d'argent contenue dans `text`, en centimes. Un nombre seul compte en euros."""
    if not isinstance(text, str):
        return None

    def decimal(match: re.Match) -> str:
        cents = match.group(2)
        return f" {match.group(1)} euros {cents if len(cents) == 2 else cents + '0'} "

    items = _items(_tokens(_DECIMAL_RE.sub(decimal, _normalize(text))))
    strong: list[int] = []
    weak: list[int] = []
    i = 0
    while i < len(items):
        kind, value, article = items[i]
        if kind != "num":
            i += 1
            continue
        following = items[i + 1][0] if i + 1 < len(items) else ""
        if following == "euro":  # « 3 euros », « 3 euros 50 », « 3 euros et 50 centimes »
            amount = value * 100
            i += 2
            if i < len(items) and items[i][0] == "num":
                after = items[i + 1][0] if i + 1 < len(items) else ""
                if after != "euro":
                    if items[i][1] >= 100:
                        return None
                    amount += items[i][1]
                    i += 2 if after == "cent" else 1
            strong.append(amount)
        elif following == "cent":  # « 50 centimes »
            strong.append(value)
            i += 2
        else:  # nombre seul : des euros
            (weak if article else strong).append(value * 100)
            i += 1
    return _single(strong, weak)
