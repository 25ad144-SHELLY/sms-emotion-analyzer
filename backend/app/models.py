"""Database tables. After a change here, add a migration in backend/migrations/versions."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, MetaData, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "pk": "pk_%(table_name)s", "uq": "uq_%(table_name)s_%(column_0_name)s", "ix": "ix_%(table_name)s_%(column_0_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s", "ck": "ck_%(table_name)s_%(constraint_name)s",
    })
    type_annotation_map = {datetime: DateTime(timezone=True)}


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lower_case"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    save_history: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class SavedPrediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("predicted_emotion IN ('sadness', 'joy', 'love', 'anger', 'fear', 'surprise', 'neutral')",
                        name="known_emotion"),
        CheckConstraint("confidence_status IN ('confident', 'uncertain', 'negated')", name="known_status"),
        Index("ix_predictions_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message: Mapped[str] = mapped_column(Text)
    predicted_emotion: Mapped[str] = mapped_column(String(16))
    confidence_status: Mapped[str] = mapped_column(String(16))
    margin: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BatchRecord(Base):
    """Totals of one analyzed file. The messages in it are never stored."""

    __tablename__ = "batch_history"
    __table_args__ = (
        CheckConstraint("total_messages >= 0 AND skipped_count >= 0", name="counts_not_negative"),
        CheckConstraint("uncertain_count BETWEEN 0 AND total_messages", name="uncertain_within_total"),
        CheckConstraint("jsonb_typeof(emotion_summary) = 'object'", name="summary_is_object"),
        Index("ix_batch_history_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    total_messages: Mapped[int] = mapped_column(Integer)
    # For each emotion: {"count": messages, "sure": how many of them were confident}
    emotion_summary: Mapped[dict[str, Any]] = mapped_column(JSONB)
    uncertain_count: Mapped[int] = mapped_column(Integer)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class RevokedToken(Base):
    """Sessions ended by logging out. A row is no longer needed once its token would have expired anyway."""

    __tablename__ = "revoked_tokens"

    jti: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)
