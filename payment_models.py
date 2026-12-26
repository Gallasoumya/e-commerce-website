from sqlalchemy import Column, DateTime, Integer, String, func

from app.database import Base


class WebhookEvent(Base):
    """One row per Razorpay webhook already processed, so repeats are ignored."""

    __tablename__ = "webhook_events"

    id = Column(Integer, primary_key=True)
    event_id = Column(String(100), nullable=False, unique=True)
    event_type = Column(String(50), nullable=False)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)