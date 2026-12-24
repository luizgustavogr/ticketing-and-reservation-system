from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    false,
    func,
)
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
    # Empty for events without a category, which have no sections. See app/venues.py.
    category: Mapped[str | None] = mapped_column(String(20))
    capacidade: Mapped[int | None]  # empty: no limit
    # Not the whole stock: the rest is in StockShard or in Section. See app/stock.py.
    disponiveis: Mapped[int | None]
    versao: Mapped[int] = mapped_column(server_default="0")
    # With numbered seats, or general admission. See app/seats.py.
    seated: Mapped[bool] = mapped_column(server_default=false())


class Section(Base):
    """Part of a place, with its own price, stock and waitlist."""

    __tablename__ = "sections"
    __table_args__ = (
        CheckConstraint("available >= 0", name="ck_section_available_not_negative"),
        UniqueConstraint("event_id", "code", name="uq_sections_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("eventos.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(50))
    price_cents: Mapped[int]
    # Both empty when there is no limit of tickets.
    capacity: Mapped[int | None]
    available: Mapped[int | None]
    per_row: Mapped[int | None]  # empty: no numbered seats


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
    # Empty in events without sections.
    section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"))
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
