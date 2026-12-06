from __future__ import annotations

import uuid

from sqlalchemy import create_engine, text

from backend.tests.conftest import (
    DEFAULT_PG_URL,
    coach_test_application_name,
    drop_test_schema,
    schema_database_url,
)


def test_drop_schema_leaves_unrelated_application_name_connected(postgres_reachable: None) -> None:
    schema = f"t_{uuid.uuid4().hex}"
    survivor_app = "coach_pgadmin_or_app_simulated"

    survivor_engine = create_engine(
        DEFAULT_PG_URL,
        pool_pre_ping=True,
        connect_args={"application_name": survivor_app},
    )
    survivor_conn = survivor_engine.connect()
    try:
        assert survivor_conn.execute(text("SELECT 1")).scalar_one() == 1

        admin = create_engine(
            DEFAULT_PG_URL,
            pool_pre_ping=True,
            connect_args={"application_name": "coach_test_admin"},
        )
        with admin.connect() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
            conn.commit()
        admin.dispose()

        test_engine = create_engine(schema_database_url(schema), pool_pre_ping=True)
        with test_engine.connect() as conn:
            conn.execute(text("SELECT current_schema()"))
        test_engine.dispose()

        drop_test_schema(schema)

        assert survivor_conn.execute(text("SELECT 1")).scalar_one() == 1
        assert coach_test_application_name(schema).startswith("coach_test_")
    finally:
        survivor_conn.close()
        survivor_engine.dispose()