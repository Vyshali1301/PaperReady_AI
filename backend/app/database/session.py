from collections.abc import Generator
import threading
from typing import Tuple

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_db_init_lock = threading.RLock()


def get_engine() -> Engine:
    """Create or return the configured PostgreSQL SQLAlchemy engine."""
    global _engine
    if _engine is None:
        with _db_init_lock:
            if _engine is None:
                _engine = create_engine(
                    settings.DATABASE_URL,
                    echo=settings.DB_ECHO,
                    pool_pre_ping=True,
                    pool_size=settings.DB_POOL_SIZE,
                    max_overflow=settings.DB_MAX_OVERFLOW,
                    pool_timeout=settings.DB_POOL_TIMEOUT,
                    connect_args={"connect_timeout": 2},
                )
    return _engine


def close_database_engine() -> None:
    """Dispose the SQLAlchemy engine connection pool cleanly."""
    global _engine, _SessionLocal
    with _db_init_lock:
        if _engine is not None:
            _engine.dispose()
            _engine = None
        _SessionLocal = None


def get_session_factory() -> sessionmaker[Session]:
    """Create or return the SQLAlchemy sessionmaker."""
    global _SessionLocal
    if _SessionLocal is None:
        with _db_init_lock:
            if _SessionLocal is None:
                _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> Tuple[bool, str]:
    """
    Attempt a real PostgreSQL connection check (SELECT 1).

    Returns (True, "connected") on success or (False, reason) on failure.
    Never falls back to SQLite or fabricates a healthy status.
    """
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "connected"
    except SQLAlchemyError as exc:
        logger.warning("PostgreSQL connection check failed: %s", exc.__class__.__name__)
        return False, f"not_connected ({exc.__class__.__name__})"
    except Exception as exc:
        logger.warning("Unexpected database check error: %s", exc.__class__.__name__)
        return False, f"not_connected ({exc.__class__.__name__})"
