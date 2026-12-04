"""SQLAlchemy database engine, session management, and declarative base."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def build_engine(database_url: str | None = None, echo: bool | None = None) -> Engine:
    """Create a SQLAlchemy Engine configured for PostgreSQL or SQLite."""
    url = database_url or settings.sqlalchemy_database_url
    sql_echo = settings.DB_ECHO if echo is None else echo
    is_sqlite = url.startswith("sqlite")

    engine_kwargs: dict[str, Any] = {
        "echo": sql_echo,
        "future": True,
    }
    if is_sqlite:
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        connect_args: dict[str, Any] = {"connect_timeout": settings.DB_CONNECT_TIMEOUT}
        if settings.DB_SSL_MODE.strip() and "sslmode=" not in url.lower():
            connect_args["sslmode"] = settings.DB_SSL_MODE.strip()
        elif ".neon.tech" in url.lower() and "sslmode=" not in url.lower():
            connect_args["sslmode"] = "require"
        engine_kwargs["connect_args"] = connect_args
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_size"] = settings.DB_POOL_SIZE
        engine_kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
        engine_kwargs["pool_timeout"] = settings.DB_POOL_TIMEOUT
        engine_kwargs["pool_recycle"] = settings.DB_POOL_RECYCLE

    db_engine = create_engine(url, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(db_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return db_engine


engine = build_engine()
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection(db_engine: Engine | None = None) -> tuple[bool, str]:
    """Verify database connectivity without exposing credentials."""
    target_engine = db_engine or engine
    try:
        with target_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, target_engine.dialect.name
    except SQLAlchemyError:
        return False, target_engine.dialect.name
