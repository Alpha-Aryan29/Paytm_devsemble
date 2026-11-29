from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import settings

# SQLite connection args for multi-threaded access
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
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
