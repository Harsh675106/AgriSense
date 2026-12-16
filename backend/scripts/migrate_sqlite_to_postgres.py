"""Copy all AgriSense data from the local SQLite file into the PostgreSQL database in DATABASE_URL.

Usage (from the backend folder):
    .venv\\Scripts\\python.exe scripts\\migrate_sqlite_to_postgres.py [path\\to\\agrisense.db]

- The source defaults to backend/agrisense.db.
- The target is DATABASE_URL from backend/.env, and it must be PostgreSQL.
- Tables are created first, the same way the server does at startup (PostGIS + create_all).
- Rows keep their ids, password hashes, field ids, timestamps and analysis payloads unchanged.
- Field shapes (stored as WKT text in SQLite) become PostGIS geometries with SRID 4326.
- Everything is copied in one transaction: either all rows are copied or none are.
- It refuses to run if any target table already has rows, so data is never duplicated.
- Afterwards the id sequences are moved past the copied ids, so new rows don't collide.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from geoalchemy2.elements import WKTElement  # noqa: E402
from sqlalchemy import create_engine, func, select, text  # noqa: E402

from app.core.database import Base, engine as target_engine  # noqa: E402
from app.models.analysis import AnalysisResult  # noqa: E402
from app.models.field import Field  # noqa: E402
from app.models.user import User  # noqa: E402

GEOMETRY_COLUMNS = {"geometry", "centroid"}
# Parent tables first so foreign keys are satisfied.
TABLES = [User.__table__, Field.__table__, AnalysisResult.__table__]


def _convert(column_name: str, value):
    if value is None:
        return None
    if column_name in GEOMETRY_COLUMNS:
        return WKTElement(str(value), srid=4326)
    if isinstance(value, datetime) and value.tzinfo is None:
        # SQLite CURRENT_TIMESTAMP is UTC without a zone marker.
        return value.replace(tzinfo=timezone.utc)
    return value


def main() -> int:
    source_path = Path(sys.argv[1]) if len(sys.argv) > 1 else BACKEND_DIR / "agrisense.db"
    if not source_path.is_file():
        print(f"SQLite file not found: {source_path}")
        return 1
    if not target_engine.url.drivername.startswith("postgresql"):
        print("DATABASE_URL in backend/.env is not PostgreSQL. Set it to the cloud database first.")
        return 1

    source_engine = create_engine(f"sqlite:///{source_path.resolve().as_posix()}")
    print(f"Source: {source_path}")
    print(f"Target: {target_engine.url.host}/{target_engine.url.database}")

    with target_engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
        conn.commit()
    Base.metadata.create_all(bind=target_engine)

    with target_engine.connect() as conn:
        non_empty = {t.name: conn.execute(select(func.count()).select_from(t)).scalar() for t in TABLES}
    non_empty = {name: n for name, n in non_empty.items() if n}
    if non_empty:
        print(f"Target already has data, nothing copied: {non_empty}")
        return 1

    with source_engine.connect() as src, target_engine.begin() as dst:
        for table in TABLES:
            rows = src.execute(select(table)).mappings().all()
            payload = [{k: _convert(k, v) for k, v in row.items()} for row in rows]
            if payload:
                dst.execute(table.insert(), payload)
            if "id" in table.c:
                dst.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {table.name}), 1), "
                    f"(SELECT MAX(id) FROM {table.name}) IS NOT NULL)"
                ))
            print(f"{table.name}: copied {len(payload)} rows")

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
