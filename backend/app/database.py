from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import settings



def normalize_db_url(url: str) -> str:
    """Hosting platforms hand out postgres:// or postgresql://; SQLAlchemy needs the psycopg 3 driver name."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = normalize_db_url(settings.DATABASE_URL)
IS_SQLITE = DATABASE_URL.startswith("sqlite")

# SQLite: allow use across threads. Postgres: drop dead pooled connections (platform restarts, idle timeouts).
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if IS_SQLITE else {},
    pool_pre_ping=not IS_SQLITE,
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def sync_id_sequences(bind) -> None:
    """Postgres: rows inserted with explicit ids (demo seed) do not advance SERIAL sequences.
    Move each sequence past the current max id so the next insert cannot collide. No-op elsewhere."""
    from sqlalchemy import text

    if bind.dialect.name != "postgresql":
        return
    for table in Base.metadata.sorted_tables:
        if "id" not in table.columns:
            continue
        bind.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
            f"COALESCE((SELECT MAX(id) FROM {table.name}), 0) + 1, false)"
        ))


def ensure_schema(bind=None) -> None:
    """Create missing tables and add missing nullable / defaulted columns (SQLite-friendly).

    create_all() never alters an existing table, so a mitra.db from an earlier version would lack
    columns added later. New columns are therefore nullable or have a server_default.
    """
    from sqlalchemy import inspect, text

    import app.models.entities  # noqa: F401  (register models)

    bind = bind or engine
    Base.metadata.create_all(bind=bind)
    insp = inspect(bind)
    with bind.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing:
                    continue
                ddl = f'ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(bind.dialect)}'
                # Only literal defaults (e.g. "0"); SQL functions like now() cannot be added by ALTER TABLE.
                if col.server_default is not None and isinstance(col.server_default.arg, str):
                    ddl += f" DEFAULT {col.server_default.arg}"
                conn.execute(text(ddl))
