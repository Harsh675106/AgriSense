import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from app.api.agriculture import router as agriculture_router
from app.api.analysis_routes import router as analysis_router
from app.api.auth import router as auth_router
from app.api.bhoonidhi import router as bhoonidhi_router
from app.api.fields import router as fields_router
from app.api.weather import router as weather_router
from app.core.config import settings
from app.core.database import Base, engine
import app.services.weather_store  # noqa: F401  (registers the weather_cache table for create_all)
from app.services.external_status import run_startup_checks

logger = logging.getLogger("agrisense.main")


def _configure_app_logging() -> None:
    """Show the app's own INFO logs (e.g. the GEE/Bhoonidhi startup report) in the terminal.

    uvicorn only configures its own loggers, so without this every logger.info() in the
    app was silently dropped and only warnings/errors reached the console.
    """
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:     [%(name)s] %(message)s"))
    for name in ("agrisense", "app"):
        app_logger = logging.getLogger(name)
        if not app_logger.handlers:
            app_logger.addHandler(handler)
        app_logger.setLevel(logging.INFO)
        app_logger.propagate = False


_configure_app_logging()


# Columns added after the first release. create_all() does not alter existing tables, so they are
# added here (only if missing), for both PostgreSQL and SQLite.
_FIELD_COLUMNS = {
    "confirmed_crop": "VARCHAR",
    "sowing_date": "DATE",
    "irrigation_method": "VARCHAR",
    "last_irrigation_date": "DATE",
    "farm_info_updated_at": "TIMESTAMP WITH TIME ZONE",
}


def _add_missing_columns() -> None:
    existing = {col["name"] for col in inspect(engine).get_columns("fields")}
    missing = {name: ddl for name, ddl in _FIELD_COLUMNS.items() if name not in existing}
    if not missing:
        return
    with engine.begin() as conn:
        for name, ddl in missing.items():
            if engine.url.drivername.startswith("sqlite"):
                ddl = "TIMESTAMP" if ddl.startswith("TIMESTAMP") else ddl
            conn.execute(text(f"ALTER TABLE fields ADD COLUMN {name} {ddl}"))
    logger.info("Added columns to fields: %s", ", ".join(missing))


def init_db() -> None:
    try:
        if engine.url.drivername.startswith("postgresql"):
            with engine.connect() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
                conn.commit()
        Base.metadata.create_all(bind=engine)
        _add_missing_columns()
        logger.info("Database tables initialized successfully.")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Database initialization failed: %s", exc)


init_db()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Replaces the deprecated @app.on_event("startup") hook; behaviour is unchanged.
    try:
        await run_startup_checks()
    except Exception as exc:  # noqa: BLE001
        logger.exception("External service startup checks failed: %s", exc)
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="AgriSense AI Irrigation Advisor backend with AOI-driven crop and moisture analysis.",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(fields_router, prefix=settings.API_V1_STR)
app.include_router(analysis_router, prefix=settings.API_V1_STR)
app.include_router(bhoonidhi_router, prefix=settings.API_V1_STR)
app.include_router(weather_router, prefix=settings.API_V1_STR)
app.include_router(agriculture_router, prefix=settings.API_V1_STR)


@app.get("/")
def read_root():
    return {
        "status": "healthy",
        "project": settings.PROJECT_NAME,
        "docs": "/docs",
    }
