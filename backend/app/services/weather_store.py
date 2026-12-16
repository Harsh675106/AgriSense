"""Downloaded weather kept in the database, so it survives server restarts.

On Render's free plan the server sleeps after 15 minutes without visitors and forgets everything in
memory. Open-Meteo's free API allows 600 calls a minute, 5,000 an hour and 10,000 a day per server
address (shared with other apps on the same host), and counts a request for more than 10 variables
or more than 2 weeks of data as several calls: the 10-year temperature normal used for growth stages
is about 260 calls. Kept here, each download is made once instead of after every restart.

Everything here fails soft: a database problem only means the data is downloaded again.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import Column, DateTime, String, Text, delete

from app.core.database import Base, SessionLocal

logger = logging.getLogger("agrisense.weather_store")

# Replaced in tests by a session factory bound to a temporary database
session_factory = SessionLocal


class WeatherCacheEntry(Base):
    __tablename__ = "weather_cache"

    key = Column(String(64), primary_key=True)  # sha256 of the request description
    kind = Column(String(16), nullable=False)  # "forecast" or "archive"
    payload = Column(Text, nullable=False)  # Open-Meteo's JSON response
    fetched_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)  # the row may be deleted after this


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _aware(value: datetime) -> datetime:
    # SQLite gives back naive datetimes; they were stored in UTC
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def load(key: str) -> Optional[Tuple[Dict[str, Any], datetime]]:
    """(payload, fetched_at in UTC) of a saved response, or None."""
    try:
        with session_factory() as db:
            row = db.get(WeatherCacheEntry, _hash(key))
            if row is None:
                return None
            return json.loads(row.payload), _aware(row.fetched_at)
    except Exception as exc:  # noqa: BLE001 - the cache must never break weather
        logger.warning("Weather cache read failed (%s); downloading instead.", exc.__class__.__name__)
        return None


def save(key: str, kind: str, payload: Dict[str, Any], keep_for: timedelta) -> None:
    """Store a response; rows past their keep-for time are removed on the way."""
    now = datetime.now(timezone.utc)
    try:
        with session_factory() as db:
            db.merge(
                WeatherCacheEntry(
                    key=_hash(key),
                    kind=kind,
                    payload=json.dumps(payload, separators=(",", ":")),
                    fetched_at=now,
                    expires_at=now + keep_for,
                )
            )
            db.execute(delete(WeatherCacheEntry).where(WeatherCacheEntry.expires_at < now))
            db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Weather cache write failed (%s).", exc.__class__.__name__)
