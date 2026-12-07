from flask import Flask


def register_blueprints(app: Flask) -> None:
    from app.routes import auth, game, pages, system, tutor

    app.register_blueprint(system.bp)
    app.register_blueprint(pages.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(tutor.bp)
    app.register_blueprint(game.bp)
