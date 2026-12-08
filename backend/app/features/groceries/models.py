"""External order lines, purchases and idempotent delivery receipts."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class ExternalOrderLine(Base):
    __tablename__ = "external_order_lines"
    __table_args__ = (
        UniqueConstraint("household_id", "client_key", name="uq_order_household_client_key"),
        CheckConstraint("outstanding_quantity >= 0", name="ck_order_quantity"),
        CheckConstraint('ordered_quantity >= 0 AND received_quantity >= 0 AND cancelled_quantity >= 0 AND (actual_cost IS NULL OR actual_cost >= 0)', name='ck_order_history_quantities'),
        CheckConstraint('ordered_quantity = outstanding_quantity + received_quantity + cancelled_quantity', name='ck_order_quantity_conservation'),
        CheckConstraint("status <> 'cancelled' OR outstanding_quantity = 0", name='ck_cancelled_order_empty'),
        CheckConstraint("status IN ('outstanding', 'cancelled')", name="ck_order_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    ingredient_key: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(32))
    outstanding_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15))
    expected_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16))
    purchase_id: Mapped[int | None] = mapped_column(ForeignKey("purchases.id", name='fk_order_purchase'), nullable=True, index=True)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15), default=0, server_default="0")
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15), default=0, server_default="0")
    cancelled_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 15), default=0, server_default="0")
    actual_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)


class Purchase(Base):
    __tablename__ = "purchases"
    __table_args__ = (UniqueConstraint("household_id", "client_key", name="uq_purchase_action"),
                     CheckConstraint('amount >= 0', name='ck_purchase_amount'),
                     CheckConstraint("(status = 'proposed' AND committed_at IS NULL) OR (status = 'recorded' AND committed_at IS NOT NULL)", name='ck_purchase_status'))
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    payload: Mapped[dict] = mapped_column(JSON)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    meal_id: Mapped[int | None] = mapped_column(ForeignKey("meal_entries.id"), nullable=True, index=True)
    party_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DeliveryReceipt(Base):
    __tablename__ = "delivery_receipts"
    __table_args__ = (UniqueConstraint("household_id", "client_key", name="uq_receipt_action"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    household_id: Mapped[int] = mapped_column(ForeignKey("households.id"), index=True)
    client_key: Mapped[str] = mapped_column(String(36))
    order_id: Mapped[int] = mapped_column(ForeignKey("external_order_lines.id"), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
