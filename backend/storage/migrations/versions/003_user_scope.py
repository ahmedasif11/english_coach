"""Per-user scope for personal tables (ADR-018).

Revision ID: 003
Revises: 002
Create Date: 2026-12-07
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PERSONAL_TABLES = (
    "profile_fact",
    "session",
    "observation",
    "dispute",
    "review",
    "job",
)


def _migration_timestamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _owner_user_id(connection: sa.Connection) -> int:
    row = connection.execute(sa.text('SELECT id FROM "user" ORDER BY id LIMIT 1')).first()
    if row is None:
        now = _migration_timestamp()
        row = connection.execute(
            sa.text('INSERT INTO "user" (created_at) VALUES (:ts) RETURNING id'),
            {"ts": now},
        ).first()
    assert row is not None
    return int(row[0])


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.create_table(
        "user",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("display_email", sa.Text(), nullable=True),
        sa.Column("auth_subject", sa.Text(), nullable=True),
        sa.Column("deleted_at", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("auth_subject", name="uq_user_auth_subject"),
    )

    now = _migration_timestamp()
    op.execute(sa.text('INSERT INTO "user" (created_at) VALUES (:ts)').bindparams(ts=now))
    connection = bind
    owner_id = _owner_user_id(connection)

    op.add_column("profile", sa.Column("user_id", sa.Integer(), nullable=True))
    op.execute(sa.text("UPDATE profile SET user_id = :uid").bindparams(uid=owner_id))
    op.drop_constraint("ck_profile_single_row", "profile", type_="check")
    op.alter_column("profile", "user_id", nullable=False)
    op.create_index("ix_profile_user_id", "profile", ["user_id"], unique=True)
    op.create_foreign_key(
        "fk_profile_user_id_user",
        "profile",
        "user",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    for table in _PERSONAL_TABLES:
        op.add_column(table, sa.Column("user_id", sa.Integer(), nullable=True))
        op.execute(sa.text(f"UPDATE {table} SET user_id = :uid").bindparams(uid=owner_id))
        op.alter_column(table, "user_id", nullable=False)
        op.create_index(f"ix_{table}_user_id", table, ["user_id"], unique=False)
        op.create_foreign_key(
            f"fk_{table}_user_id_user",
            table,
            "user",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )

    op.execute(
        sa.text(
            """
            UPDATE dispute d
            SET user_id = o.user_id
            FROM observation o
            WHERE d.observation_id = o.id
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE review r
            SET user_id = s.user_id
            FROM session s
            WHERE r.session_id = s.id
            """
        )
    )

    op.add_column("app_setting", sa.Column("user_id", sa.Integer(), nullable=True))
    op.execute(sa.text("UPDATE app_setting SET user_id = :uid").bindparams(uid=owner_id))
    op.alter_column("app_setting", "user_id", nullable=False)
    op.drop_constraint("app_setting_pkey", "app_setting", type_="primary")
    op.create_primary_key("pk_app_setting_user_key", "app_setting", ["user_id", "key"])
    op.create_foreign_key(
        "fk_app_setting_user_id_user",
        "app_setting",
        "user",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.execute(
        sa.text(
            """
            CREATE SEQUENCE IF NOT EXISTS profile_id_seq;
            ALTER TABLE profile ALTER COLUMN id SET DEFAULT nextval('profile_id_seq');
            SELECT setval(
                'profile_id_seq',
                GREATEST(COALESCE((SELECT MAX(id) FROM profile), 0), 1)
            );
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.drop_constraint("fk_app_setting_user_id_user", "app_setting", type_="foreignkey")
    op.drop_constraint("pk_app_setting_user_key", "app_setting", type_="primary")
    op.create_primary_key("app_setting_pkey", "app_setting", ["key"])
    op.drop_column("app_setting", "user_id")

    for table in reversed(_PERSONAL_TABLES):
        op.drop_constraint(f"fk_{table}_user_id_user", table, type_="foreignkey")
        op.drop_index(f"ix_{table}_user_id", table_name=table)
        op.drop_column(table, "user_id")

    op.drop_constraint("fk_profile_user_id_user", "profile", type_="foreignkey")
    op.drop_index("ix_profile_user_id", table_name="profile")
    op.drop_column("profile", "user_id")
    op.create_check_constraint("ck_profile_single_row", "profile", "id = 1")

    op.execute(sa.text("ALTER TABLE profile ALTER COLUMN id DROP DEFAULT"))
    op.execute(sa.text("DROP SEQUENCE IF EXISTS profile_id_seq"))

    op.drop_table("user")