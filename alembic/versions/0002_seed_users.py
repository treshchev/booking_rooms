"""Первоначальные пользователи из задания. Хранятся только хэши паролей"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

users = sa.table(
    "users",
    sa.column("username", sa.String),
    sa.column("password_hash", sa.String),
    sa.column("role", sa.String),
)


def upgrade() -> None:
    op.bulk_insert(
        users,
        [
            {
                "username": "alice",
                "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$T6/NcQM7n776B20HtlgB4Q$O1iWqrHlDaBEshJteJR422aN60Q4ohhbD1vQnHykKAs",  # noqa: E501
                "role": "employee",
            },
            {
                "username": "bob",
                "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$WBEfRWRp6ybJww59JVQ/OQ$cetgkRsAGBp2dTy+R1jT8m3qxGerbcegERx8dXxGmiI",  # noqa: E501
                "role": "employee",
            },
            {
                "username": "admin",
                "password_hash": "$argon2id$v=19$m=65536,t=3,p=4$gYQW9gd/kydr3zOd001b8Q$ccyVXJ1FLPSGpTTJghGWNs3LrWTbffvStIVINCAV6e8",  # noqa: E501
                "role": "admin",
            },
        ],
    )


def downgrade() -> None:
    op.execute(users.delete().where(users.c.username.in_(["alice", "bob", "admin"])))
