"""Lista de espera: pedidos sem prazo e índices da fila e das telas"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("pedidos", "expira_em", nullable=True)
    op.create_index(
        "ix_pedidos_em_espera",
        "pedidos",
        ["evento_id", "id"],
        postgresql_where=sa.text("status = 'em_espera'"),
    )
    # Serve também para buscar só por evento, então substitui o índice antigo.
    op.create_index("ix_pedidos_evento_id_id", "pedidos", ["evento_id", "id"])
    op.drop_index("ix_pedidos_evento_id", "pedidos")


def downgrade() -> None:
    op.execute(
        "UPDATE pedidos SET expira_em = criado_em, status = 'expirado', "
        "publicado_em = coalesce(publicado_em, criado_em) WHERE expira_em IS NULL"
    )
    op.create_index("ix_pedidos_evento_id", "pedidos", ["evento_id"])
    op.drop_index("ix_pedidos_evento_id_id", "pedidos")
    op.drop_index("ix_pedidos_em_espera", "pedidos")
    op.alter_column("pedidos", "expira_em", nullable=False)
