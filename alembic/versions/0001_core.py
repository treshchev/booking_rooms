"""Таблицы ядра и ограничение непересечения броней"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Нужно, чтобы в одном GiST-индексе сравнивать и число (=), и интервал (&&)
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("username", sa.String(64), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.CheckConstraint("role IN ('employee', 'admin')", name="users_role_check"),
    )
    op.create_table(
        "resources",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("capacity", sa.BigInteger, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "bookings",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("resource_id", sa.BigInteger, sa.ForeignKey("resources.id"), nullable=False),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("comment", sa.String(500)),
        sa.Column("calendar_data_stale", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled')", name="bookings_status_check"
        ),
        sa.CheckConstraint("starts_at < ends_at", name="bookings_interval_check"),
    )

    # Главная гарантия: две активные брони одной переговорки не пересекаются.
    # '[)' — конец не входит в интервал, поэтому смежные брони разрешены.
    # WHERE — отменённая бронь освобождает время.
    op.execute(
        """
        ALTER TABLE bookings ADD CONSTRAINT bookings_no_overlap
        EXCLUDE USING gist (
            resource_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
        )
        WHERE (status IN ('pending', 'confirmed'))
        """
    )

    # Список своих броней с сортировкой по началу и по времени создания
    op.create_index("bookings_user_starts_idx", "bookings", ["user_id", "starts_at"])
    op.create_index("bookings_user_created_idx", "bookings", ["user_id", "created_at"])
    # Поиск просроченных броней фоновой задачей
    op.create_index(
        "bookings_pending_created_idx",
        "bookings",
        ["created_at"],
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("key", sa.Uuid, primary_key=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("booking_id", sa.BigInteger, sa.ForeignKey("bookings.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.drop_table("bookings")
    op.drop_table("resources")
    op.drop_table("users")
