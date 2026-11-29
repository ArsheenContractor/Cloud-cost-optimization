"""add_operator_status_column

Revision ID: 801d59590bd7
Revises: adab4a5edc9d
Create Date: 2026-08-16 00:24:36.955003

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '801d59590bd7'
down_revision: Union[str, Sequence[str], None] = 'adab4a5edc9d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TABLE policy_evaluations ADD COLUMN IF NOT EXISTS operator_status VARCHAR NOT NULL DEFAULT 'Pending'")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('policy_evaluations', 'operator_status')
