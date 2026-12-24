"""numbered seats

Existing events stay general admission.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "eventos", sa.Column("seated", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.add_column("pedidos", sa.Column("seat", sa.Integer))
    # A seat is free again when its order is declined or expires.
    op.create_index(
        "uq_pedidos_seat",
        "pedidos",
        ["evento_id", "seat"],
        unique=True,
        postgresql_where=sa.text("seat IS NOT NULL AND status IN ('reservado', 'confirmado')"),
    )


def downgrade() -> None:
    op.drop_index("uq_pedidos_seat", "pedidos")
    op.drop_column("pedidos", "seat")
    op.drop_column("eventos", "seated")
