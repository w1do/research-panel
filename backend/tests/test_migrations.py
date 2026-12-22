"""Schema created by Alembic and the snapshots retention function."""

from __future__ import annotations

import psycopg
from alembic.config import Config
from alembic.script import ScriptDirectory

from tests.conftest import BACKEND_ROOT, TEST_DATABASE_URL, libpq_dsn

EXPECTED_TABLES = {
    "app_settings",
    "audit_log",
    "competitor_candidates",
    "competitor_discoveries",
    "competitors",
    "content_briefs",
    "domain_backlinks",
    "domain_metrics_monthly",
    "key_queries",
    "keyword_metrics",
    "metrics",
    "projects",
    "provider_spend",
    "recommendations",
    "runs",
    "semrush_insights",
    "service_settings",
    "snapshots",
}


def test_migration_creates_schema(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        }
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        function = connection.execute(
            "SELECT proname FROM pg_proc WHERE proname = 'purge_expired_snapshots'"
        ).fetchone()

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    script = ScriptDirectory.from_config(config)

    assert tables == EXPECTED_TABLES
    assert revision is not None
    assert revision[0] == script.get_current_head()
    assert function is not None


def test_retention_function_removes_old_snapshots(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL), autocommit=True) as connection:
        connection.execute("INSERT INTO app_settings (retention_days) VALUES (30)")
        project_id = connection.execute(
            "INSERT INTO projects (name) VALUES ('retention') RETURNING id"
        ).fetchone()[0]  # type: ignore[index]
        run_id = connection.execute(
            "INSERT INTO runs (project_id, kind) VALUES (%s, 'research') RETURNING id",
            (project_id,),
        ).fetchone()[0]  # type: ignore[index]
        connection.execute(
            """
            INSERT INTO snapshots (run_id, project_id, created_at)
            VALUES
                (%(run_id)s, %(project_id)s, now() - interval '60 days'),
                (%(run_id)s, %(project_id)s, now())
            """,
            {"run_id": run_id, "project_id": project_id},
        )
        deleted = connection.execute("SELECT purge_expired_snapshots()").fetchone()[0]  # type: ignore[index]
        remaining = connection.execute(
            "SELECT count(*) FROM snapshots WHERE project_id = %s",
            (project_id,),
        ).fetchone()[0]  # type: ignore[index]

    assert deleted == 1
    assert remaining == 1


def test_migration_0003_adds_diff_and_system_actor(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'snapshots'"
            )
        }
        constraint = connection.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_audit_log_audit_actor'"
        ).fetchone()
        indexes = {
            row[0] for row in connection.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'runs'")
        }

    assert "diff" in columns
    assert constraint is not None
    assert "system" in constraint[0]
    assert "ix_runs_project_id_kind" in indexes


def test_migration_0003_downgrade_and_upgrade() -> None:
    from sqlalchemy.engine import make_url

    database_name = "research_panel_migration_0003"
    url = make_url(TEST_DATABASE_URL).set(database=database_name)
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{database_name}"')
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    dsn = libpq_dsn(url.render_as_string(hide_password=False))
    try:
        from alembic import command

        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_diff_column(connection) is True
        command.downgrade(config, "0002")
        with psycopg.connect(dsn) as connection:
            assert _has_diff_column(connection) is False
            constraint = connection.execute(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname = 'ck_audit_log_audit_actor'"
            ).fetchone()
        assert constraint is not None
        assert "system" not in constraint[0]
        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_diff_column(connection) is True
    finally:
        with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')


def _has_diff_column(connection: psycopg.Connection) -> bool:
    row = connection.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_name = 'snapshots' AND column_name = 'diff'"
    ).fetchone()
    return row is not None


def test_migration_0004_service_region_and_pages_proxy(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        service_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'service_settings'"
            )
        }
        app_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'app_settings'"
            )
        }

    assert "region" not in service_columns
    assert "pages_proxy_url_encrypted" in app_columns


def test_migration_0009_adds_discovery_mode(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        column = connection.execute(
            "SELECT column_default, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'competitor_discoveries' AND column_name = 'mode'"
        ).fetchone()

    assert column is not None
    assert "'combined'" in str(column[0])
    assert column[1] == "NO"


def test_migration_0010_creates_semrush_tables(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
            )
        }
        keyword_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'keyword_metrics'"
            )
        }
        domain_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'domain_metrics_monthly'"
            )
        }
        backlink_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'domain_backlinks'"
            )
        }
        insight_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'semrush_insights'"
            )
        }
        keyword_constraints = {
            row[0]
            for row in connection.execute(
                "SELECT conname FROM pg_constraint WHERE conrelid = 'keyword_metrics'::regclass"
            )
        }
        insight_indexes = {
            row[0]
            for row in connection.execute(
                "SELECT indexname FROM pg_indexes WHERE tablename = 'semrush_insights'"
            )
        }

    assert {
        "keyword_metrics",
        "domain_metrics_monthly",
        "domain_backlinks",
        "semrush_insights",
    } <= tables
    assert {
        "project_id",
        "keyword",
        "keyword_norm",
        "month",
        "search_volume",
        "cpc",
        "keyword_difficulty",
        "competitive_density",
        "intents",
        "trends",
        "serp_features",
        "source",
        "fetched_at",
    } <= keyword_columns
    assert {
        "project_id",
        "domain",
        "month",
        "rank",
        "organic_positions",
        "organic_traffic",
        "positions_top3",
        "positions_top4_10",
        "positions_top11_20",
        "new_keywords",
        "lost_keywords",
        "branded_traffic",
        "fetched_at",
    } <= domain_columns
    assert {
        "project_id",
        "domain",
        "score",
        "backlinks_count",
        "domains_count",
        "follows",
        "nofollows",
        "new_backlinks",
        "lost_backlinks",
        "fetched_at",
    } <= backlink_columns
    assert {"project_id", "kind", "subject", "payload", "fetched_at"} <= insight_columns
    assert "uq_keyword_metrics_project_id_keyword_norm_month" in keyword_constraints
    assert "ix_semrush_insights_project_id_kind" in insight_indexes


def test_migration_0010_downgrade_and_upgrade() -> None:
    from sqlalchemy.engine import make_url

    database_name = "research_panel_migration_0010"
    url = make_url(TEST_DATABASE_URL).set(database=database_name)
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{database_name}"')
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    dsn = libpq_dsn(url.render_as_string(hide_password=False))
    try:
        from alembic import command

        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_table(connection, "keyword_metrics") is True
        command.downgrade(config, "0009")
        with psycopg.connect(dsn) as connection:
            assert _has_table(connection, "keyword_metrics") is False
            assert _has_table(connection, "domain_metrics_monthly") is False
            assert _has_table(connection, "domain_backlinks") is False
            assert _has_table(connection, "semrush_insights") is False
        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_table(connection, "semrush_insights") is True
    finally:
        with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')


def _has_table(connection: psycopg.Connection, table: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_name = %s",
        (table,),
    ).fetchone()
    return row is not None


def test_migration_0004_downgrade_and_upgrade() -> None:
    from sqlalchemy.engine import make_url

    database_name = "research_panel_migration_0004"
    url = make_url(TEST_DATABASE_URL).set(database=database_name)
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{database_name}"')
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    dsn = libpq_dsn(url.render_as_string(hide_password=False))
    try:
        from alembic import command

        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "service_settings", "region") is False
            assert _has_column(connection, "app_settings", "pages_proxy_url_encrypted") is True
        command.downgrade(config, "0003")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "service_settings", "region") is True
            assert _has_column(connection, "app_settings", "pages_proxy_url_encrypted") is False
        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "service_settings", "region") is False
            assert _has_column(connection, "app_settings", "pages_proxy_url_encrypted") is True
    finally:
        with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')


def _has_column(connection: psycopg.Connection, table: str, column: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_name = %s AND column_name = %s",
        (table, column),
    ).fetchone()
    return row is not None


def test_migration_0005_content_briefs_and_recommendation_error_code(
    migrated_database: None,
) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        brief_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'content_briefs'"
            )
        }
        recommendation_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'recommendations'"
            )
        }
        indexes = {
            row[0]
            for row in connection.execute(
                "SELECT indexname FROM pg_indexes WHERE tablename = 'content_briefs'"
            )
        }

    assert {
        "id",
        "run_id",
        "project_id",
        "cluster_id",
        "target_keyword",
        "page_type",
        "model",
        "status",
        "error",
        "error_code",
        "prompt",
        "payload",
        "created_at",
    } <= brief_columns
    assert "error_code" in recommendation_columns
    assert "ix_content_briefs_run_id_created_at" in indexes
    assert "ix_content_briefs_project_id_created_at" in indexes


def test_migration_0006_competitor_discovery_schema(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        }
        competitor_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'competitors'"
            )
        }
        app_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'app_settings'"
            )
        }
        constraint = connection.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'ck_competitors_competitor_source'"
        ).fetchone()

    assert {"competitor_candidates", "competitor_discoveries"} <= tables
    assert {"score", "discovered_at", "best_url"} <= competitor_columns
    assert {
        "competitor_exclude_domains",
        "competitor_autoadd_threshold",
        "competitor_serp_keywords",
        "competitor_min_sources",
        "competitor_portal_pagesinindex",
        "competitor_portal_vis",
    } <= app_columns
    assert constraint is not None
    assert "'auto'" in constraint[0]


def test_migration_0006_downgrade_and_upgrade() -> None:
    from sqlalchemy.engine import make_url

    database_name = "research_panel_migration_0006"
    url = make_url(TEST_DATABASE_URL).set(database=database_name)
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{database_name}"')
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    dsn = libpq_dsn(url.render_as_string(hide_password=False))
    try:
        from alembic import command

        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "competitors", "score") is True
            assert _has_column(connection, "app_settings", "competitor_autoadd_threshold") is True
        command.downgrade(config, "0005")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "competitors", "score") is False
            assert _has_column(connection, "app_settings", "competitor_autoadd_threshold") is False
        command.upgrade(config, "head")
    finally:
        with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')


def test_migration_0007_adds_discovery_calibration(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'competitor_discoveries'"
            )
        }

    assert "calibration" in columns


def test_migration_0007_downgrade_and_upgrade() -> None:
    from sqlalchemy.engine import make_url

    database_name = "research_panel_migration_0007"
    url = make_url(TEST_DATABASE_URL).set(database=database_name)
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{database_name}"')
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    dsn = libpq_dsn(url.render_as_string(hide_password=False))
    try:
        from alembic import command

        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "competitor_discoveries", "calibration") is True
        command.downgrade(config, "0006")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "competitor_discoveries", "calibration") is False
        command.upgrade(config, "head")
    finally:
        with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')


def test_migration_0008_provider_spend(migrated_database: None) -> None:
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL)) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        }
        app_columns = {
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'app_settings'"
            )
        }

    assert "provider_spend" in tables
    assert {
        "provider_spend_limits",
        "provider_spend_rates",
        "provider_spend_warn_percent",
    } <= app_columns


def test_migration_0008_downgrade_and_upgrade() -> None:
    from sqlalchemy.engine import make_url

    database_name = "research_panel_migration_0008"
    url = make_url(TEST_DATABASE_URL).set(database=database_name)
    with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
        admin.execute(f'CREATE DATABASE "{database_name}"')
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url.render_as_string(hide_password=False))
    dsn = libpq_dsn(url.render_as_string(hide_password=False))
    try:
        from alembic import command

        command.upgrade(config, "head")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "app_settings", "provider_spend_limits") is True
        command.downgrade(config, "0007")
        with psycopg.connect(dsn) as connection:
            assert _has_column(connection, "app_settings", "provider_spend_limits") is False
        command.upgrade(config, "head")
    finally:
        with psycopg.connect(libpq_dsn(TEST_DATABASE_URL, database="postgres"), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)')
