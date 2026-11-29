"""add_unique_active_decision_constraint

Revision ID: adab4a5edc9d
Revises: 108c0324c531
Create Date: 2026-08-02 16:47:56.655029

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'adab4a5edc9d'
down_revision: Union[str, Sequence[str], None] = '108c0324c531'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Pre-Migration Data Cleanup (Safe deactivation of duplicates, preferring is_primary DESC)
    connection = op.get_bind()
    dialect = connection.dialect.name
    where_clause = "is_active = true" if dialect == "postgresql" else "is_active = 1"

    count_result = connection.execute(sa.text(f"""
        WITH ranked_decisions AS (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY instance_id 
                       ORDER BY is_primary DESC, created_at DESC, id DESC
                   ) as rn
            FROM optimization_decisions
            WHERE {where_clause}
        )
        SELECT COUNT(*) FROM ranked_decisions WHERE rn > 1
    """)).scalar()

    import logging
    logger = logging.getLogger("alembic.runtime.migration")
    logger.info(f"Migration Audit: Detected {count_result} duplicate active decisions to deactivate.")

    if count_result > 0:
        connection.execute(sa.text(f"""
            WITH ranked_decisions AS (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY instance_id 
                           ORDER BY is_primary DESC, created_at DESC, id DESC
                       ) as rn
                FROM optimization_decisions
                WHERE {where_clause}
            )
            UPDATE optimization_decisions
            SET is_active = false
            WHERE id IN (
                SELECT id FROM ranked_decisions WHERE rn > 1
            )
        """))
        logger.info(f"Migration Audit: Successfully deactivated {count_result} duplicate active decisions.")

    # 2. Dialect-Specific Creation of Partial Unique Index
    if dialect == "postgresql":
        op.create_index(
            'idx_unique_active_decision_per_resource',
            'optimization_decisions',
            ['instance_id'],
            unique=True,
            postgresql_where=sa.text('is_active = true')
        )
    else:
        # SQLite and other development databases
        connection.execute(sa.text("""
            CREATE UNIQUE INDEX idx_unique_active_decision_per_resource 
            ON optimization_decisions(instance_id) 
            WHERE is_active = 1 OR is_active = true;
        """))


def downgrade() -> None:
    connection = op.get_bind()
    dialect = connection.dialect.name
    if dialect == "postgresql":
        op.drop_index('idx_unique_active_decision_per_resource', table_name='optimization_decisions')
    else:
        connection.execute(sa.text("DROP INDEX IF EXISTS idx_unique_active_decision_per_resource"))
