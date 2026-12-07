import uuid

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects import mysql

from app.extensions import db

GRADES = ("cp-ce1", "ce2-cm1", "cm2")
AVATARS = ("robot", "fox", "cat", "owl", "panda", "dino")


def _new_public_id() -> str:
    return uuid.uuid4().hex


class Player(db.Model):
    """Un joueur = un pseudo + un avatar + un niveau. Aucune donnée personnelle."""

    __tablename__ = "players"
    __table_args__ = (UniqueConstraint("nickname_key", name="uq_players_nickname_key"),)

    id = db.Column(db.Integer, primary_key=True)
    # Identifiant exposé par l'API : non devinable, contrairement à l'id entier.
    public_id = db.Column(db.String(32), unique=True, nullable=False, default=_new_public_id)
    nickname = db.Column(db.String(20), nullable=False)
    # Pseudo en casefold : sert à la connexion et interdit « Léa » et « léa » à la fois.
    # Collation binaire sous MySQL : sinon « lea » et « léa » seraient le même pseudo en base
    # mais pas en Python. Nullable, comme pin_hash, pour les joueurs créés avant les comptes.
    nickname_key = db.Column(
        db.String(20).with_variant(mysql.VARCHAR(20, collation="utf8mb4_bin"), "mysql"),
        nullable=True,
    )
    pin_hash = db.Column(db.String(255), nullable=True)  # jamais le code en clair
    avatar = db.Column(db.String(16), nullable=False)
    grade = db.Column(db.String(16), nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)

    progress = db.relationship("Progress", cascade="all, delete-orphan", passive_deletes=True)
    attempts = db.relationship("Attempt", cascade="all, delete-orphan", passive_deletes=True)
    badges = db.relationship("Badge", cascade="all, delete-orphan", passive_deletes=True)
    questions = db.relationship("GameQuestion", cascade="all, delete-orphan", passive_deletes=True)

    def to_dict(self) -> dict:
        return {
            "id": self.public_id,
            "nickname": self.nickname,
            "avatar": self.avatar,
            "grade": self.grade,
        }


class Progress(db.Model):
    __tablename__ = "progress"
    __table_args__ = (UniqueConstraint("player_id", "skill", name="uq_progress_player_skill"),)

    id = db.Column(db.Integer, primary_key=True)
    player_id = db.Column(
        db.Integer, db.ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill = db.Column(db.String(32), nullable=False)
    level = db.Column(db.Integer, nullable=False, default=1)
    xp = db.Column(db.Integer, nullable=False, default=0)


class Attempt(db.Model):
    __tablename__ = "attempts"
    __table_args__ = (db.Index("ix_attempts_player_created", "player_id", "created_at"),)

    id = db.Column(db.Integer, primary_key=True)
    player_id = db.Column(
        db.Integer, db.ForeignKey("players.id", ondelete="CASCADE"), nullable=False
    )
    game = db.Column(db.String(32), nullable=False)
    topic = db.Column(db.String(64), nullable=True)  # leçon ; NULL pour les anciens essais
    expected = db.Column(db.String(255))
    given = db.Column(db.String(255))
    correct = db.Column(db.Boolean, nullable=False)
    created_at = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)


class GameQuestion(db.Model):
    """Une question posée à un joueur. La réponse attendue et les indices restent ici, en
    base : le navigateur ne reçoit que `token`, qui ne contient aucune information."""

    __tablename__ = "game_questions"

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(32), unique=True, nullable=False, default=_new_public_id)
    player_id = db.Column(
        db.Integer, db.ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    game = db.Column(db.String(32), nullable=False)  # "eclair", "marchand" ou "lecon"
    # Leçon de la question (math_generators.TOPICS_BY_GRADE). "" pour les lignes d'avant.
    topic = db.Column(db.String(64), nullable=False, default="", server_default="")
    prompt = db.Column(db.String(500), nullable=False)
    expected = db.Column(db.String(32), nullable=False)
    unit = db.Column(db.String(16), nullable=False)
    hint1 = db.Column(db.String(255), nullable=False)
    hint2 = db.Column(db.String(255), nullable=False)
    errors = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    solved = db.Column(db.Boolean, nullable=False, default=False, server_default=db.text("0"))
    created_at = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)


class Badge(db.Model):
    __tablename__ = "badges"
    __table_args__ = (UniqueConstraint("player_id", "code", name="uq_badges_player_code"),)

    id = db.Column(db.Integer, primary_key=True)
    player_id = db.Column(
        db.Integer, db.ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code = db.Column(db.String(32), nullable=False)
    awarded_at = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)
