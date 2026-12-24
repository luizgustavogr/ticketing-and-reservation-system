"""event categories, with sections that have their own price and stock

Existing events have no category and stay as they are.
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

HOLDS = "seat IS NOT NULL AND status IN ('reservado', 'confirmado')"


def upgrade() -> None:
    op.add_column("eventos", sa.Column("category", sa.String(20)))
    # Both empty when there is no limit of tickets.
    op.alter_column("eventos", "capacidade", nullable=True)
    op.alter_column("eventos", "disponiveis", nullable=True)
    op.create_table(
        "sections",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "event_id",
            sa.Integer,
            sa.ForeignKey("eventos.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("price_cents", sa.Integer, nullable=False),
        sa.Column("capacity", sa.Integer),
        sa.Column("available", sa.Integer),
        sa.Column("per_row", sa.Integer),
        sa.CheckConstraint("available >= 0", name="ck_section_available_not_negative"),
        sa.UniqueConstraint("event_id", "code", name="uq_sections_code"),
    )
    op.add_column("pedidos", sa.Column("section_id", sa.Integer, sa.ForeignKey("sections.id")))
    # Each section numbers its seats from 1. Events without sections share the same rule.
    op.drop_index("uq_pedidos_seat", "pedidos")
    op.create_index(
        "uq_pedidos_seat",
        "pedidos",
        ["evento_id", "section_id", "seat"],
        unique=True,
        postgresql_where=sa.text(HOLDS),
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    # Events with sections cannot exist in the previous version. This refuses to run
    # while there are any, instead of deleting sold tickets.
    op.execute(
        """
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM sections) THEN
            RAISE EXCEPTION 'delete the events with a category before going back';
          END IF;
        END $$
        """
    )
    op.drop_index("uq_pedidos_seat", "pedidos")
    op.drop_column("pedidos", "section_id")
    op.create_index(
        "uq_pedidos_seat",
        "pedidos",
        ["evento_id", "seat"],
        unique=True,
        postgresql_where=sa.text(HOLDS),
    )
    op.drop_table("sections")
    op.alter_column("eventos", "disponiveis", nullable=False)
    op.alter_column("eventos", "capacidade", nullable=False)
    op.drop_column("eventos", "category")
