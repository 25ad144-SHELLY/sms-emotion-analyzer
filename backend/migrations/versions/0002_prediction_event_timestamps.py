"""Store prediction receipt and completion timestamps."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("predictions", sa.Column("received_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("predictions", sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("predictions", "analyzed_at")
    op.drop_column("predictions", "received_at")
