"""Расширение: оборудование переговорок"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "equipment",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        # NULL — оборудование лежит на складе
        sa.Column("resource_id", sa.BigInteger, sa.ForeignKey("resources.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('projector', 'whiteboard', 'video_conference')", name="equipment_kind_check"
        ),
    )
    # Поиск оборудования в переговорке и переговорок по виду оборудования
    op.create_index("equipment_resource_kind_idx", "equipment", ["resource_id", "kind"])
    op.create_index("equipment_kind_idx", "equipment", ["kind"])


def downgrade() -> None:
    op.drop_table("equipment")
