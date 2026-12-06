"""initial schema (baseline built from the models)

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-05
"""
from alembic import op

from database.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Baseline: creates every table/index/constraint defined in database/models.py.
    # Later schema changes: `alembic revision --autogenerate -m "..."`.
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
