"""Adiciona a versão do evento, usada pela estratégia otimista"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("eventos", sa.Column("versao", sa.Integer, server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("eventos", "versao")
