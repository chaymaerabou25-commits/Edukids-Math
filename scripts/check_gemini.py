"""Diagnostic manuel : vérifie que Gemini répond vraiment avec la clé de .env.

Usage (depuis la racine du projet) :
    python scripts/check_gemini.py [--list-models] [-n 5]
    python scripts/check_gemini.py -n 1 --situation chat --nickname Test --text "J'aime les dinosaures"

Fait de vrais appels réseau : ce n'est pas un test pytest. La valeur de GEMINI_API_KEY
n'est jamais affichée ; toute sortie passe par redact().
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from app.services.llm_service import SITUATIONS, LLMService  # noqa: E402
from config import Config  # noqa: E402

_SECRET = os.getenv("GEMINI_API_KEY", "")


def redact(text: str) -> str:
    return text.replace(_SECRET, "***") if _SECRET else text


def out(text: str = "") -> None:
    print(redact(text))


class _MemoryHandler(logging.Handler):
    """Garde les logs du service : reply() avale les exceptions, la cause n'est que là."""

    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.lines: list[str] = []
        self.setFormatter(logging.Formatter("%(levelname)s %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(redact(self.format(record)))


def diagnose(service: LLMService, logs: list[str], quota_hit: bool) -> str:
    text = "\n".join(logs)
    if not service.configured:
        return "clé absente (GEMINI_API_KEY vide ou .env introuvable)"
    if "(429)" in text:
        return "429 : quota dépassé"
    if "Délai court dépassé" in text:
        return "délai court dépassé (GEMINI_SOFT_TIMEOUT_MS) : Gemini a mis trop de temps"
    if not logs:
        if quota_hit:
            return "cooldown après un 429 (aucun appel envoyé)"
        return "repli sans log (cause inconnue)"
    if "Erreur API Gemini 404" in text:
        return "modèle inexistant (404)"
    for code in ("400", "401", "403"):
        if f"Erreur API Gemini {code}" in text:
            return f"clé invalide ou requête refusée ({code})"
    if "Erreur API Gemini" in text:
        return "erreur côté API Gemini (voir le code dans le log)"
    if "Réponse vide" in text:
        return "réponse vide : bloquée par les filtres de sécurité Gemini (ou tout le budget parti en réflexion)"
    if "filtre de sortie" in text:
        return "filtre de sortie (content_filter.is_safe_for_children)"
    if "Invalid JSON" in text or "json_invalid" in text or "EOF while parsing" in text:
        return "JSON tronqué ou invalide (max_output_tokens trop bas ?)"
    if "validation error" in text:
        return "JSON valide mais hors schéma (longueur ou bornes)"
    if "Erreur inattendue" in text:
        if "imeout" in text:
            return "timeout (GEMINI_TIMEOUT_MS)"
        return "erreur inattendue : réseau ou SDK (voir la trace)"
    return "cause non reconnue (voir le log)"


def list_models(service: LLMService) -> None:
    out("\nModèles disponibles pour cette clé (generateContent) :")
    try:
        # On passe par le client du service : seul llm_service.py importe google.genai.
        names = sorted(
            m.name.removeprefix("models/")
            for m in service._client.models.list()
            if "generateContent" in (getattr(m, "supported_actions", None) or [])
        )
    except Exception as exc:  # diagnostic : on veut voir l'erreur, pas planter
        out(f"  impossible de lister les modèles : {type(exc).__name__}: {exc}")
        return
    for name in names:
        out(f"  {name}")
    if not names:
        out("  (aucun)")


def probe(service: LLMService) -> None:
    """Le service ne journalise que le code HTTP : un appel minimal donne le message d'erreur."""
    out("\nSonde (appel minimal, sans schéma ni filtres) :")
    try:
        response = service._client.models.generate_content(model=service.model, contents="Dis bonjour.")
        out(f"  OK : {(response.text or '').strip()[:80]!r}")
        out("  => clé et modèle valides : c'est la configuration de l'appel (schéma, filtres) qui est refusée.")
    except Exception as exc:
        code = getattr(exc, "code", "?")
        status = getattr(exc, "status", "")
        message = getattr(exc, "message", None) or str(exc)
        out(f"  {type(exc).__name__} {code} {status} : {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-n", type=int, default=5, help="nombre d'appels (défaut : 5)")
    parser.add_argument("--list-models", action="store_true", help="lister les modèles même sans erreur")
    parser.add_argument(
        "--situation", choices=sorted(SITUATIONS), default="hello", help="situation (défaut : hello)"
    )
    parser.add_argument("--text", default=None, help="ce que dit l'enfant (champ child_text)")
    parser.add_argument("--nickname", default=None, help="pseudo du joueur (défaut : aucun)")
    args = parser.parse_args()

    context = {}
    if args.nickname:
        context["nickname"] = args.nickname
    if args.text is not None:
        context["child_text"] = args.text

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    handler = _MemoryHandler()
    service_log = logging.getLogger("app.services.llm_service")
    service_log.addHandler(handler)
    service_log.setLevel(logging.DEBUG)
    service_log.propagate = False  # sinon logging réécrit les lignes sur stderr, sans masquage

    service = LLMService.from_config(
        {name: getattr(Config, name) for name in dir(Config) if name.startswith("GEMINI_")}
    )
    out(f"Modèle : {service.model}")
    out(f"Clé    : {'présente' if service.configured else 'absente'}")
    out(f"Timeout: {Config.GEMINI_TIMEOUT_MS} ms (délai court : {service.soft_timeout_ms} ms)")
    out(f"Situation : {args.situation}  contexte : {context}\n")

    ok, latencies, causes, quota_hit = 0, [], [], False
    for i in range(1, args.n + 1):
        handler.lines.clear()
        start = time.perf_counter()
        reply = service.reply(args.situation, context)
        ms = (time.perf_counter() - start) * 1000
        latencies.append(ms)

        out(f"[{i}/{args.n}] source={reply.source:<8} {ms:7.0f} ms  {reply.emoji} {reply.message}")
        if reply.source == "gemini":
            ok += 1
            continue
        cause = diagnose(service, handler.lines, quota_hit)
        quota_hit = quota_hit or cause.startswith("429")
        causes.append(cause)
        out(f"        cause : {cause}")
        for line in handler.lines:
            for sub in line.splitlines():
                out(f"        log   : {sub}")

    out(f"\nRésumé : {ok}/{args.n} via gemini, latence moyenne {sum(latencies) / len(latencies):.0f} ms")
    for cause in dict.fromkeys(causes):
        out(f"  repli x{causes.count(cause)} : {cause}")

    api_error = any("(40" in c or "API Gemini" in c for c in causes)
    if service.configured and api_error:
        probe(service)
    if service.configured and (args.list_models or api_error):
        list_models(service)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
