"""jeu de maths : leçon (topic) sur les questions et les essais

Revision ID: 5b7c2e9d41aa
Revises: 8ea53eb57ce7
Create Date: 2026-12-08 10:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5b7c2e9d41aa'
down_revision = '8ea53eb57ce7'
branch_labels = None
depends_on = None

_TABLES = ('game_questions', 'attempts')


def upgrade():
    # Questions déjà en base : topic = '' (la leçon n'était pas enregistrée).
    with op.batch_alter_table('game_questions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('topic', sa.String(length=64), server_default='', nullable=False))
    with op.batch_alter_table('attempts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('topic', sa.String(length=64), nullable=True))

    # Le jeu « calcul_eclair » s'appelle maintenant « eclair » (« marchand » ne change pas).
    for table in _TABLES:
        op.execute(f"UPDATE {table} SET game = 'eclair' WHERE game = 'calcul_eclair'")


def downgrade():
    # L'ancien code ne connaît que « calcul_eclair » et « marchand ». Les questions de leçon
    # (« lecon ») restent telles quelles : il ne les relit jamais.
    for table in _TABLES:
        op.execute(f"UPDATE {table} SET game = 'calcul_eclair' WHERE game = 'eclair'")

    with op.batch_alter_table('attempts', schema=None) as batch_op:
        batch_op.drop_column('topic')
    with op.batch_alter_table('game_questions', schema=None) as batch_op:
        batch_op.drop_column('topic')
