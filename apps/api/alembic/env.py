from logging.config import fileConfig
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from alembic import context
from sqlalchemy import engine_from_config, pool

from skyguard_api.config import get_settings
from skyguard_api.db.base import Base
from skyguard_api.models import (  # noqa: F401
    Alert,
    ApiKey,
    AuditLog,
    Feedback,
    Imputation,
    IngestEvent,
    Observation,
    SensorHealth,
    Station,
    User,
    Verdict,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
sync_url = settings.database_url.replace("+asyncpg", "+psycopg2")
if "?" in sync_url:
    _parts = urlsplit(sync_url)
    _params = [
        ("sslmode", v) if k == "ssl" else (k, v)
        for k, v in parse_qsl(_parts.query, keep_blank_values=True)
    ]
    sync_url = urlunsplit(
        (_parts.scheme, _parts.netloc, _parts.path, urlencode(_params), _parts.fragment)
    )
config.set_main_option("sqlalchemy.url", sync_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
