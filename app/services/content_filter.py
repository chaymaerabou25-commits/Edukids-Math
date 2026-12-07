"""Filtre de sortie : dernier rempart avant d'envoyer un texte à l'enfant."""

import re

# Liste volontairement courte : à compléter au fil des tests.
_BLOCKED_TERMS = (
    "merde", "putain", "connard", "salope", "enculé", "fuck", "shit", "bitch",
    "sexe", "sex", "suicide", "drogue", "tuer",
)  # fmt: skip

_BLOCKED_RE = re.compile(r"\b(?:" + "|".join(_BLOCKED_TERMS) + r")\b", re.IGNORECASE)
# Chaque motif couvre le jeton entier, pour servir à la fois à la détection et au masquage.
_LINK = r"(?:https?://|www\.)\S*"
_EMAIL = r"\S*@\w\S*"
_PHONE = r"\b\d{2}[ .]?\d{2}[ .]?\d{2}[ .]?\d{2}[ .]?\d{2}\b"
_LINK_OR_CONTACT_RE = re.compile("|".join((_LINK, _EMAIL, _PHONE)), re.IGNORECASE)

MASK = "[masqué]"


def is_safe_for_children(*texts: str) -> bool:
    """Faux si un texte contient un terme interdit, un lien, un e-mail ou un numéro de téléphone."""
    return not any(_BLOCKED_RE.search(t) or _LINK_OR_CONTACT_RE.search(t) for t in texts if t)


def mask_contact_info(text: str) -> str:
    """Remplace les e-mails, liens et numéros de téléphone par « [masqué] »."""
    return _LINK_OR_CONTACT_RE.sub(MASK, text)
