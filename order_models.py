from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import relationship

from app.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # pending, paid, packed, shipped, delivered, cancelled, refund_requested, refunded
    status = Column(String(20), nullable=False, default="pending")
    total = Column(Numeric(10, 2), nullable=False)
    shipping_address = Column(Text, nullable=False)  # copy taken at order time
    razorpay_order_id = Column(String(64), unique=True)
    refund_status = Column(String(20))  # None, requested, refunded, rejected
    refund_reason = Column(String(500))
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_name = Column(String(255), nullable=False)
    unit_price = Column(Numeric(10, 2), nullable=False)
    quantity = Column(Integer, nullable=False)

    order = relationship("Order", back_populates="items")