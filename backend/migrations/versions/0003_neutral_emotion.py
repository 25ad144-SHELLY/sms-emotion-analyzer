"""Allow neutral as a predicted emotion."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

NAME = op.f("ck_predictions_known_emotion")
SIX = "'sadness', 'joy', 'love', 'anger', 'fear', 'surprise'"


def upgrade() -> None:
    op.drop_constraint(NAME, "predictions", type_="check")
    op.create_check_constraint(NAME, "predictions", f"predicted_emotion IN ({SIX}, 'neutral')")


def downgrade() -> None:
    """Fails, and changes nothing, while neutral predictions are saved. Deleting or relabelling them is not for a migration."""
    op.drop_constraint(NAME, "predictions", type_="check")
    op.create_check_constraint(NAME, "predictions", f"predicted_emotion IN ({SIX})")
