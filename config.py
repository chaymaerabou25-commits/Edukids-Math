import os
from datetime import timedelta

from dotenv import load_dotenv
from sqlalchemy.pool import StaticPool

load_dotenv()


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


class Config:
    # MySQL en développement/démo (voir .env.example). Sans DATABASE_URL, repli sur un fichier SQLite.
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///kiko_dev.db")
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,  # évite les connexions MySQL mortes
        "pool_recycle": 280,  # recycle avant le timeout MySQL
    }

    # Signe les cookies de session. Pas de valeur par défaut : create_app refuse de démarrer sans.
    SECRET_KEY = os.getenv("SECRET_KEY")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # À activer derrière HTTPS. En local (HTTP), un cookie Secure ne serait pas renvoyé.
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
    # Hachage du code secret (werkzeug). Volontairement lent : ne pas alléger hors tests.
    PIN_HASH_METHOD = "scrypt"

    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    # L'API Gemini refuse (400) tout délai inférieur à 10 s.
    GEMINI_TIMEOUT_MS = _int("GEMINI_TIMEOUT_MS", 10000)
    # Délai court : passé ce temps, Kiko répond avec un message préécrit (jeu vocal).
    GEMINI_SOFT_TIMEOUT_MS = _int("GEMINI_SOFT_TIMEOUT_MS", 4000)
    GEMINI_COOLDOWN_SECONDS = _int("GEMINI_COOLDOWN_SECONDS", 60)

    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_DEFAULT = "200 per hour"
    TUTOR_RATE_LIMIT = os.getenv("TUTOR_RATE_LIMIT", "30 per minute")
    # Connexion : par pseudo (devinette du code d'un joueur) et par adresse IP.
    LOGIN_RATE_LIMIT_NICKNAME = "5 per minute"
    LOGIN_RATE_LIMIT_IP = "20 per minute"


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "cle-de-test-uniquement"
    PIN_HASH_METHOD = "pbkdf2:sha256:1000"  # rapide : des centaines d'inscriptions par suite
    SESSION_COOKIE_SECURE = False
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_ENGINE_OPTIONS = {
        "connect_args": {"check_same_thread": False},
        "poolclass": StaticPool,
    }
    GEMINI_API_KEY = ""
    RATELIMIT_ENABLED = False
