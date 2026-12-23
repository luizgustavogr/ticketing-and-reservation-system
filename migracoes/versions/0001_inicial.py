"""Cria eventos e pedidos"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "eventos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("nome", sa.String(200), nullable=False),
        sa.Column("capacidade", sa.Integer, nullable=False),
        sa.Column("disponiveis", sa.Integer, nullable=False),
        sa.CheckConstraint("disponiveis >= 0", name="ck_disponiveis_nao_negativo"),
    )
    op.create_table(
        "pedidos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("evento_id", sa.Integer, sa.ForeignKey("eventos.id"), nullable=False),
        sa.Column("comprador", sa.String(100), nullable=False),
        sa.Column(
            "criado_em", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_pedidos_evento_id", "pedidos", ["evento_id"])


def downgrade() -> None:
    op.drop_table("pedidos")
    op.drop_table("eventos")
