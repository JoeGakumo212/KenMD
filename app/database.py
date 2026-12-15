import os
import time
from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
    connect_args={"charset": "utf8mb4", "connect_timeout": 5},
)
SessionLocal = sessionmaker(bind=engine, autoflush=True, autocommit=False)
Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def wait_for_db(attempts: int | None = None) -> None:
    on_vercel = bool(os.environ.get("VERCEL"))
    if attempts is None:
        attempts = 2 if on_vercel else 40
    pause = 0.5 if on_vercel else 2
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:
            last_error = exc
            if attempt < attempts - 1:
                time.sleep(pause)
    raise RuntimeError("MySQL did not become ready") from last_error
