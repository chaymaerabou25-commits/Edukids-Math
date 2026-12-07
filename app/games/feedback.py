"""Messages locaux du jeu de maths : tout ce que Kiko dit sans passer par Gemini."""

import random

from app.games.math_generators import format_euros
from app.games.math_generators import reveals_answer as _digits_reveal
from app.services.answer_parser import numbers_in, parse_euros

MAX_ERRORS = 3  # à la 3e erreur, Kiko donne la solution

UNCLEAR = ("Je n'ai pas bien compris, tu peux répéter ?", "🤔")

_CORRECT = (
    ("Bravo {nickname} ! C'est la bonne réponse !", "⭐"),
    ("Super {nickname}, c'est exact !", "🎉"),
    ("Oui {nickname} ! Tu as trouvé !", "🚀"),
)
_CORRECT_ANONYMOUS = (
    ("Bravo ! C'est la bonne réponse !", "⭐"),
    ("Super, c'est exact !", "🎉"),
    ("Oui ! Tu as trouvé !", "🚀"),
)
_REVEALED = (
    "Ce n'est pas grave, tu as bien cherché ! La réponse était {answer}.",
    "Tu as bien essayé ! Il fallait trouver {answer}. On continue !",
)
INCORRECT_EMOJI = "💪"

# Erreurs de l'API du jeu, lues par l'enfant.
BAD_CHOICE = "Je ne connais pas ce jeu. Retourne au tableau de bord et choisis-en un !"
BAD_LESSON = "Cette leçon n'est pas pour ta classe. Choisis-en une dans ton tableau de bord !"
NOT_FOUND = "Je ne retrouve pas cette question. On en prend une nouvelle ?"
ALREADY_DONE = "Cette question est déjà terminée. On passe à la suivante !"


def correct(nickname: str | None) -> tuple[str, str]:
    """(message, emoji) pour une bonne réponse, avec le pseudo s'il est connu."""
    if nickname:
        message, emoji = random.choice(_CORRECT)
        return message.format(nickname=nickname), emoji
    return random.choice(_CORRECT_ANONYMOUS)


def answer_text(answer: int, unit: str) -> str:
    """La réponse telle que Kiko la dit : « 12 » ou « 3 euros 50 »."""
    return format_euros(answer, spoken=True) if unit == "cents" else str(answer)


def given_text(value: int, unit: str) -> str:
    """Ce que l'enfant a répondu, reconstruit à partir du nombre compris (jamais son texte)."""
    return format_euros(value) if unit == "cents" else str(value)


def revealed(answer: int, unit: str) -> tuple[str, str]:
    return random.choice(_REVEALED).format(answer=answer_text(answer, unit)), "💡"


def reveals_answer(text: str, answer: int, unit: str) -> bool:
    """Vrai si `text` contient la réponse comme nombre isolé, en chiffres ou en lettres."""
    if not text:
        return False
    if _digits_reveal(text, answer, unit):
        return True
    numbers = numbers_in(text)
    if unit != "cents":
        return answer in numbers
    euros, cents = divmod(answer, 100)
    if (cents == 0 and euros in numbers) or (euros == 0 and cents in numbers):
        return True
    return parse_euros(text) == answer
