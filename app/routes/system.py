from flask import Blueprint, current_app, jsonify

bp = Blueprint("system", __name__)


@bp.get("/api/health")
def health():
    llm = current_app.extensions["kiko_llm"]
    return jsonify({"status": "ok", "llm_configured": llm.configured})
