"""Situação do pedido, prazo da reserva, outbox e cobranças"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pedidos", sa.Column("status", sa.String(20)))
    op.add_column("pedidos", sa.Column("expira_em", sa.DateTime(timezone=True)))
    op.add_column("pedidos", sa.Column("publicado_em", sa.DateTime(timezone=True)))
    # Pedidos anteriores a esta etapa já eram vendas concluídas.
    op.execute(
        "UPDATE pedidos SET status = 'confirmado', expira_em = criado_em, publicado_em = criado_em"
    )
    op.alter_column("pedidos", "status", nullable=False)
    op.alter_column("pedidos", "expira_em", nullable=False)
    # Índices parciais: guardam só os pedidos pendentes, que são poucos.
    op.create_index(
        "ix_pedidos_a_publicar",
        "pedidos",
        ["id"],
        postgresql_where=sa.text("publicado_em IS NULL AND status = 'reservado'"),
    )
    op.create_index(
        "ix_pedidos_a_expirar",
        "pedidos",
        ["expira_em"],
        postgresql_where=sa.text("status = 'reservado'"),
    )
    op.create_table(
        "cobrancas",
        sa.Column("pedido_id", sa.Integer, sa.ForeignKey("pedidos.id"), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("cobrancas")
    op.drop_index("ix_pedidos_a_expirar", "pedidos")
    op.drop_index("ix_pedidos_a_publicar", "pedidos")
    op.drop_column("pedidos", "publicado_em")
    op.drop_column("pedidos", "expira_em")
    op.drop_column("pedidos", "status")
