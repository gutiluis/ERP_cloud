from __future__ import annotations

import enum

from datetime import datetime

from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)

from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db
from app.models.mixin import TimeStampModel

if TYPE_CHECKING:
    from app.models.orders import Order, OrderItem


class FulfillmentStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUBMITTED = "submitted"
    FAILED = "failed"
    ON_HOLD = "on_hold"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class Fulfillment(TimeStampModel):
    __tablename__ = "fulfillments"

    __table_args__ = (
        Index("ix_fulfillments_status_retry", "status", "next_retry_at"),
        Index("ix_fulfillments_order_id", "order_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    order_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    external_order_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        unique=True,
    )

    status: Mapped[FulfillmentStatus] = mapped_column(
        db.Enum(
            FulfillmentStatus,
            native_enum=False,
            validate_strings=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=FulfillmentStatus.PENDING,
        server_default="pending",
        index=True,
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    last_error: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    order: Mapped[Order] = db.relationship(
        "Order",
        back_populates="fulfillments",
    )

    items: Mapped[list[FulfillmentItem]] = db.relationship(
        "FulfillmentItem",
        back_populates="fulfillment",
        cascade="save-update, merge",
    )


class FulfillmentItem(TimeStampModel):
    __tablename__ = "fulfillment_items"

    __table_args__ = (
        UniqueConstraint(
            "fulfillment_id",
            "order_item_id",
            name="uq_fulfillment_order_item",
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_fulfillment_item_quantity_positive",
        ),
        Index("ix_fulfillment_items_order_item_id", "order_item_id"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    fulfillment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fulfillments.id", ondelete="RESTRICT"),
        nullable=False,
    )

    order_item_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("order_items.id", ondelete="RESTRICT"),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    fulfillment: Mapped[Fulfillment] = db.relationship(
        "Fulfillment",
        back_populates="items",
    )

    order_item: Mapped[OrderItem] = db.relationship(
        "OrderItem",
        back_populates="fulfillment_items",
    )
