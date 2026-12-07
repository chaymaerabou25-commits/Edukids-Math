"""Pages HTML. Elles sont statiques : pseudo, avatar et niveau arrivent par /api/auth/me."""

from flask import Blueprint, redirect, render_template

from app.auth import LOGIN_PAGE, current_player, login_required

bp = Blueprint("pages", __name__)

DASHBOARD_PAGE = "/dashboard"


@bp.after_request
def no_store(response):
    # Sans cela, « Précédent » réafficherait le tableau de bord après une déconnexion.
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/")
def home():
    return redirect(DASHBOARD_PAGE if current_player() else LOGIN_PAGE)


@bp.get("/login")
def login():
    if current_player():
        return redirect(DASHBOARD_PAGE)
    return render_template("login.html")


@bp.get("/jeu/maths")
@login_required
def math_game():
    # Le jeu (?game=…) ou la leçon (?lesson=…) est lu dans l'URL par math_game.js.
    return render_template("game.html")


@bp.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")
