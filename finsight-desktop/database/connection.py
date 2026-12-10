import logging
from contextlib import contextmanager
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from config import DATABASE_URL
from database.models import Base

logger = logging.getLogger(__name__)

# SQLite foreign key support
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
ScopedSession = scoped_session(SessionLocal)

def _run_light_migrations():
    """Add columns introduced after the first release (SQLite friendly)."""
    if not DATABASE_URL.startswith("sqlite"):
        return
    wanted = {
        "agents": {
            "risk_appetite": "FLOAT DEFAULT 0.5",
            "patience": "INTEGER DEFAULT 5",
            "style": "VARCHAR(30) DEFAULT 'balanced'",
        },
    }
    try:
        with engine.connect() as conn:
            for table, columns in wanted.items():
                existing = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}
                if not existing:
                    continue
                for column, ddl in columns.items():
                    if column not in existing:
                        conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
                        logger.info("Migration applied: %s.%s column added", table, column)
            conn.commit()
    except Exception as exc:  # noqa: BLE001 - never block startup on a migration
        logger.warning("Light migration skipped: %s", exc)


def init_db():
    """Create tables if they don't exist and run initial setup."""
    logger.info("Initializing database tables...")
    Base.metadata.create_all(bind=engine)
    _run_light_migrations()
    logger.info("Database initialized successfully.")

@contextmanager
def get_db():
    """Context manager for thread-safe database sessions."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
