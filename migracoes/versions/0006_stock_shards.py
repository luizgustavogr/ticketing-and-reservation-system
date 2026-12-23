"""stock split into shards

Existing events need no conversion: their stock stays in eventos.disponiveis, where
purchases look once the shards are empty or do not exist.
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_shards",
        sa.Column(
            "event_id", sa.Integer, sa.ForeignKey("eventos.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("shard", sa.Integer, nullable=False),
        sa.Column("available", sa.Integer, nullable=False),
        sa.PrimaryKeyConstraint("event_id", "shard"),
        sa.CheckConstraint("available >= 0", name="ck_available_not_negative"),
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE eventos e SET disponiveis = disponiveis + s.total
        FROM (SELECT event_id, sum(available) AS total FROM stock_shards GROUP BY 1) s
        WHERE s.event_id = e.id
        """
    )
    op.drop_table("stock_shards")
