from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

from app.extensions import db, limiter, migrate
from app.routes import register_blueprints
from app.services.llm_service import LLMService


def create_app(config_object="config.Config") -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.json.ensure_ascii = False  # accents lisibles dans les réponses JSON

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY manquante : les sessions ne peuvent pas être signées. Ajoute dans .env"
            ' une ligne SECRET_KEY=... (python -c "import secrets; print(secrets.token_hex(32))").'
        )

    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)

    from app import models  # noqa: F401  (enregistre les modèles pour Flask-Migrate)

    app.extensions["kiko_llm"] = LLMService.from_config(app.config)

    register_blueprints(app)

    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException):
        if exc.code == 429:  # limite de débit : phrase pour un enfant, pas « 5 per 1 minute »
            return jsonify({"error": "Trop d'essais ! Attends une minute, puis réessaie."}), 429
        return jsonify({"error": exc.description}), exc.code

    return app
