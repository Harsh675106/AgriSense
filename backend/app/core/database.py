from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import BASE_DIR, settings


def _resolve_sqlite_path(url: str) -> str:
    """Anchor a relative SQLite path (e.g. ``sqlite:///./agrisense.db``) to the backend folder.

    Without this, the database file depends on the shell's working directory, so starting
    uvicorn from the project root silently creates a second, empty database there.
    """
    parsed = make_url(url)
    database = parsed.database
    if not database or database == ":memory:" or database.startswith("file:"):
        return url
    path = Path(database)
    if path.is_absolute():
        return url
    resolved = (BASE_DIR / path).resolve().as_posix()
    query = url.split("?", 1)[1] if "?" in url else ""
    return f"{parsed.drivername}:///{resolved}" + (f"?{query}" if query else "")


# Normalize database URL
db_url = settings.DATABASE_URL
if db_url.startswith("postgresql://"):
    db_url = "postgresql+psycopg2://" + db_url[len("postgresql://"):]
elif db_url.startswith("sqlite"):
    db_url = _resolve_sqlite_path(db_url)

if db_url.startswith("sqlite"):
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True
    )
else:
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20
    )

# Session factory for handling requests
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()

def get_db():
    """
    Dependency generator that creates a database session and closes it after the request.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
