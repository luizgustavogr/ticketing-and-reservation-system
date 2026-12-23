"""Um pedido por chave de idempotência"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pedidos", sa.Column("chave_idempotencia", sa.String(100)))
    # Pedidos antigos não têm chave: recebem uma única, derivada do id.
    op.execute("UPDATE pedidos SET chave_idempotencia = 'legado-' || id")
    op.alter_column("pedidos", "chave_idempotencia", nullable=False)
    op.create_unique_constraint(
        "pedidos_chave_idempotencia_key", "pedidos", ["chave_idempotencia"]
    )


def downgrade() -> None:
    op.drop_column("pedidos", "chave_idempotencia")
