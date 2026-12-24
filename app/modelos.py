from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, false, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Status(StrEnum):
    EM_ESPERA = "em_espera"  # na lista de espera, sem ingresso
    RESERVADO = "reservado"  # ocupa um ingresso, aguardando pagamento
    CONFIRMADO = "confirmado"  # pago
    RECUSADO = "recusado"  # pagamento negado, ingresso devolvido
    EXPIRADO = "expirado"  # prazo esgotado, ingresso devolvido
    DESISTIU = "desistiu"  # saiu da lista de espera


# In these situations the order holds a ticket, and its seat if there is one.
HOLDS_TICKET = (Status.RESERVADO, Status.CONFIRMADO)


class Evento(Base):
    __tablename__ = "eventos"
    __table_args__ = (CheckConstraint("disponiveis >= 0", name="ck_disponiveis_nao_negativo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    capacidade: Mapped[int]
    # Not the whole stock: most of it is in StockShard. See app/stock.py.
    disponiveis: Mapped[int]
    versao: Mapped[int] = mapped_column(server_default="0")
    # With numbered seats, or general admission. See app/seats.py.
    seated: Mapped[bool] = mapped_column(server_default=false())


class StockShard(Base):
    __tablename__ = "stock_shards"
    __table_args__ = (CheckConstraint("available >= 0", name="ck_available_not_negative"),)

    event_id: Mapped[int] = mapped_column(
        ForeignKey("eventos.id", ondelete="CASCADE"), primary_key=True
    )
    shard: Mapped[int] = mapped_column(primary_key=True)
    available: Mapped[int]


class Pedido(Base):
    __tablename__ = "pedidos"

    id: Mapped[int] = mapped_column(primary_key=True)
    evento_id: Mapped[int] = mapped_column(ForeignKey("eventos.id"), index=True)
    comprador: Mapped[str] = mapped_column(String(100))
    chave_idempotencia: Mapped[str] = mapped_column(String(100), unique=True)
    status: Mapped[str] = mapped_column(String(20), default=Status.RESERVADO)
    # Empty in general admission and while on the waitlist.
    seat: Mapped[int | None]
    # Vazio enquanto está em espera.
    expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Vazio = ainda falta enviar ao RabbitMQ (padrão outbox).
    publicado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Cobranca(Base):
    """Faz o papel do banco de dados do provedor de pagamento, que é simulado."""

    __tablename__ = "cobrancas"

    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20))  # aprovada, recusada ou estornada
