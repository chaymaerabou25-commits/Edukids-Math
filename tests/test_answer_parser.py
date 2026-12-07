import pytest

from app.services.answer_parser import parse_euros, parse_number

NUMBERS = [
    # chiffres
    ("13", 13),
    ("  7 ", 7),
    ("0", 0),
    ("1 000", 1000),
    ("1 000", 1000),
    ("12.500", 12500),
    ("c'est 13 !", 13),
    ("C'EST 13 !!!", 13),
    ("13, 13 !", 13),
    ("13 ou treize", 13),
    # lettres : nombres simples
    ("zéro", 0),
    ("un", 1),
    ("une", 1),
    ("neuf", 9),
    ("dix", 10),
    ("treize", 13),
    ("Treize.", 13),
    ("seize", 16),
    ("dix-sept", 17),
    ("dix huit", 18),
    ("dix-neuf", 19),
    ("vingt", 20),
    ("vingt et un", 21),
    ("vingt-et-un", 21),
    ("vingt-deux", 22),
    ("trente et une", 31),
    ("quarante-cinq", 45),
    ("soixante", 60),
    ("soixante et un", 61),
    # lettres : les pièges entre 70 et 99
    ("soixante-dix", 70),
    ("soixante et onze", 71),
    ("soixante-douze", 72),
    ("soixante-dix-sept", 77),
    ("soixante dix neuf", 79),
    ("quatre-vingts", 80),
    ("quatre vingt", 80),
    ("quatre-vingt-un", 81),
    ("quatre-vingt-dix", 90),
    ("quatre-vingt-douze", 92),
    ("quatre-vingt-dix-neuf", 99),
    ("septante", 70),
    ("septante-deux", 72),
    ("huitante", 80),
    ("octante et un", 81),
    ("nonante-neuf", 99),
    # centaines et milliers
    ("cent", 100),
    ("cent un", 101),
    ("cent vingt-trois", 123),
    ("deux cents", 200),
    ("trois cent quatre-vingt-dix-sept", 397),
    ("mille", 1000),
    ("mille deux cents", 1200),
    ("deux mille", 2000),
    ("trois mille quatre cent cinquante-six", 3456),
    # phrases, accents, majuscules, ponctuation
    ("je pense que c'est douze", 12),
    ("Euh... QUATRE-VINGT-DOUZE ?", 92),
    ("la réponse est soixante-dix-sept.", 77),
    ("ZERO", 0),
    ("c'est un douze", 12),  # « un » article
    ("je dirais une vingtaine, non : vingt", 20),
    ("douze, oui douze", 12),
]

NOT_NUMBERS = [
    "",
    "   ",
    "je ne sais pas",
    "bonjour Kiko",
    "?!...",
    "3 ou 4",
    "treize ou quatorze",
    "13 non 14",
    "douze treize",
    "dix vingt",
    "3,50",
    None,
    13,
]


@pytest.mark.parametrize("text, expected", NUMBERS)
def test_parse_number(text, expected):
    assert parse_number(text) == expected


@pytest.mark.parametrize("text", NOT_NUMBERS)
def test_parse_number_returns_none(text):
    assert parse_number(text) is None


EUROS = [
    ("3 euros 50", 350),
    ("trois euros cinquante", 350),
    ("3,50", 350),
    ("3,50 €", 350),
    ("3.50 euros", 350),
    ("3,5", 350),
    ("3€50", 350),
    ("3 € 50", 350),
    ("3 euros et 50 centimes", 350),
    ("Trois euros et cinquante centimes !", 350),
    ("3 euros 5", 305),
    ("3,05 €", 305),
    ("0,50 €", 50),
    ("50 centimes", 50),
    ("cinquante centimes", 50),
    ("un centime", 1),
    ("4", 400),
    ("quatre", 400),
    ("4 €", 400),
    ("quatre euros", 400),
    ("un euro", 100),
    ("c'est 12 euros !", 1200),
    ("je pense que c'est douze euros", 1200),
    ("le marchand rend vingt et un euros", 2100),
    ("quatre-vingt-douze euros", 9200),
    ("soixante-dix-sept euros quatre-vingts", 7780),
    ("1 000 euros", 100000),
    ("3,50 € oui 3 euros 50", 350),
]

NOT_EUROS = [
    "",
    "je ne sais pas",
    "des euros",
    "3 euros ou 4 euros",
    "3,50 ou 4,50",
    "2 euros 150",
    None,
    3.5,
]


@pytest.mark.parametrize("text, expected", EUROS)
def test_parse_euros(text, expected):
    assert parse_euros(text) == expected


@pytest.mark.parametrize("text", NOT_EUROS)
def test_parse_euros_returns_none(text):
    assert parse_euros(text) is None
