"""Accounts, saved predictions, batch totals and ended sessions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def when(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=NOW, nullable=False)


def owner(table: str) -> tuple[sa.Column, sa.ForeignKeyConstraint]:
    return (sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=f"fk_{table}_user_id", ondelete="CASCADE"))


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("save_history", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        when("created_at"),
        when("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lower_case")),
    )
    op.create_table(
        "predictions",
        sa.Column("id", sa.Uuid(), nullable=False),
        *owner("predictions"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("predicted_emotion", sa.String(16), nullable=False),
        sa.Column("confidence_status", sa.String(16), nullable=False),
        sa.Column("margin", sa.Float(), nullable=False),
        when("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_predictions"),
        sa.CheckConstraint("predicted_emotion IN ('sadness', 'joy', 'love', 'anger', 'fear', 'surprise')",
                           name=op.f("ck_predictions_known_emotion")),
        sa.CheckConstraint("confidence_status IN ('confident', 'uncertain', 'negated')",
                           name=op.f("ck_predictions_known_status")),
    )
    op.create_index("ix_predictions_user_id_created_at", "predictions", ["user_id", "created_at"])
    op.create_table(
        "batch_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        *owner("batch_history"),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("total_messages", sa.Integer(), nullable=False),
        sa.Column("emotion_summary", postgresql.JSONB(), nullable=False),
        sa.Column("uncertain_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        when("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_batch_history"),
        sa.CheckConstraint("total_messages >= 0 AND skipped_count >= 0", name=op.f("ck_batch_history_counts_not_negative")),
        sa.CheckConstraint("uncertain_count BETWEEN 0 AND total_messages", name=op.f("ck_batch_history_uncertain_within_total")),
        sa.CheckConstraint("jsonb_typeof(emotion_summary) = 'object'", name=op.f("ck_batch_history_summary_is_object")),
    )
    op.create_index("ix_batch_history_user_id_created_at", "batch_history", ["user_id", "created_at"])
    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("jti", name="pk_revoked_tokens"),
    )
    op.create_index("ix_revoked_tokens_expires_at", "revoked_tokens", ["expires_at"])


def downgrade() -> None:
    for table in ("revoked_tokens", "batch_history", "predictions", "users"):
        op.drop_table(table)
