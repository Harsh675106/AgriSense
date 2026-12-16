"""Open-Meteo's free API refuses requests ("429 Too Many Requests") once the per-address limit is used up.

On Render (shared outgoing address) the weather page failed with a 429 and showed the whole request URL.
These tests use a fake Open-Meteo (httpx.MockTransport) and a temporary SQLite store: no network, no Neon.
"""
import asyncio
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services import open_meteo_client as om
from app.services import weather_store
from app.services.weather_service import WeatherService

DAILY = ("et0_fao_evapotranspiration", "precipitation_sum")
OK_BODY = {"latitude": 30.25, "longitude": 75.65, "daily": {"time": ["2026-12-17"], "et0_fao_evapotranspiration": [1.4], "precipitation_sum": [0.0]}}


def _limit(kind):
    reasons = {
        "minute": "Minutely API request limit exceeded. Please try again in one minute.",
        "hour": "Hourly API request limit exceeded. Please try again in the next hour.",
        "day": "Daily API request limit exceeded. Please try again tomorrow.",
    }
    return httpx.Response(429, json={"error": True, "reason": reasons[kind]})


class FakeOpenMeteo:
    """Answers with the queued responses in order and records every request."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return self.responses.pop(0) if self.responses else httpx.Response(200, json=OK_BODY)


@pytest.fixture
def store(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    weather_store.WeatherCacheEntry.__table__.create(engine)
    monkeypatch.setattr(weather_store, "session_factory", sessionmaker(bind=engine))
    om._forecast_cache.clear()
    om._archive_cache.clear()
    monkeypatch.setattr(om, "MINUTE_LIMIT_RETRY_S", 0.0)
    yield sessionmaker(bind=engine)
    om._forecast_cache.clear()
    om._archive_cache.clear()


def _serve(monkeypatch, fake):
    monkeypatch.setattr(om, "_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake)))
    return fake


def _forecast(**kw):
    return asyncio.run(om.fetch_forecast(30.25, 75.65, daily=DAILY, past_days=3, forecast_days=8, **kw))


def _age_saved_rows(store, hours):
    with store() as db:
        db.execute(update(weather_store.WeatherCacheEntry).values(fetched_at=datetime.now(timezone.utc) - timedelta(hours=hours)))
        db.commit()


def test_forecast_is_saved_and_reused_after_a_restart(store, monkeypatch):
    fake = _serve(monkeypatch, FakeOpenMeteo())
    first = _forecast()
    assert first["daily"]["et0_fao_evapotranspiration"] == [1.4] and first["_model"] == "ecmwf_ifs025"
    om._forecast_cache.clear()  # a server restart empties memory; the database copy remains
    again = _forecast()
    assert len(fake.requests) == 1 and again["daily"] == first["daily"] and "_stale_note" not in again


@pytest.mark.parametrize("kind, words", [("hour", "per-hour limit"), ("day", "per-day limit")])
def test_refusal_is_not_repeated_with_the_second_model(store, monkeypatch, kind, words):
    fake = _serve(monkeypatch, FakeOpenMeteo(_limit(kind)))
    with pytest.raises(om.WeatherRateLimited) as caught:
        _forecast()
    message = str(caught.value)
    assert len(fake.requests) == 1  # best_match would only use more of the same limit
    assert words in message and "Open-Meteo" in message
    assert "api.open-meteo.com" not in message and "latitude=" not in message


def test_per_minute_refusal_is_retried_once(store, monkeypatch):
    fake = _serve(monkeypatch, FakeOpenMeteo(_limit("minute")))
    data = _forecast()
    assert len(fake.requests) == 2 and data["daily"]["precipitation_sum"] == [0.0]


def test_saved_forecast_stands_in_when_refused_and_is_labelled(store, monkeypatch):
    _serve(monkeypatch, FakeOpenMeteo())
    _forecast()
    om._forecast_cache.clear()
    monkeypatch.setattr(om, "FORECAST_FRESH", timedelta(0))  # the saved copy is no longer fresh, so Open-Meteo is asked
    fake = _serve(monkeypatch, FakeOpenMeteo(_limit("hour")))
    data = _forecast()
    assert len(fake.requests) == 1
    assert data["daily"]["et0_fao_evapotranspiration"] == [1.4]
    assert "saved at" in data["_stale_note"] and "busy" in data["_stale_note"]
    assert "forecast saved" in om.source_label(data)


def test_saved_forecast_older_than_six_hours_is_not_used(store, monkeypatch):
    _serve(monkeypatch, FakeOpenMeteo())
    _forecast()
    om._forecast_cache.clear()
    _age_saved_rows(store, hours=7)
    _serve(monkeypatch, FakeOpenMeteo(_limit("hour")))
    with pytest.raises(om.WeatherRateLimited):
        _forecast()


def test_server_errors_give_a_short_message_without_the_url(store, monkeypatch):
    fake = _serve(monkeypatch, FakeOpenMeteo(httpx.Response(500), httpx.Response(502)))
    with pytest.raises(om.WeatherDataError) as caught:
        _forecast()
    assert len(fake.requests) == 2  # a server error does try the second model
    message = str(caught.value)
    assert "HTTP 500" in message and "HTTP 502" in message and "open-meteo.com" not in message


def test_history_is_saved_for_a_year_and_used_when_refused(store, monkeypatch):
    fake = _serve(monkeypatch, FakeOpenMeteo())

    def archive():
        return asyncio.run(om.fetch_archive_daily(30.2, 75.6, date(2016, 1, 1), date(2025, 12, 31), ("temperature_2m_max",)))

    archive()
    om._archive_cache.clear()
    archive()
    assert len(fake.requests) == 1  # second call came from the database

    om._archive_cache.clear()
    _age_saved_rows(store, hours=400 * 24)  # older than its refresh time; past weather has not changed
    fake = _serve(monkeypatch, FakeOpenMeteo(_limit("day")))
    assert archive()["daily"]["time"] == ["2026-12-17"]
    assert len(fake.requests) == 1


def test_store_failures_never_break_weather(store, monkeypatch):
    def broken():
        raise RuntimeError("database down")

    monkeypatch.setattr(weather_store, "session_factory", broken)
    fake = _serve(monkeypatch, FakeOpenMeteo())
    assert _forecast()["_model"] == "ecmwf_ifs025"
    assert len(fake.requests) == 1


def test_weather_page_shows_when_a_saved_forecast_was_downloaded():
    saved_at = datetime(2026, 12, 17, 3, 40, tzinfo=timezone.utc)  # 09:10 IST
    data = {
        "_model": "ecmwf_ifs025",
        "_model_label": om.MODEL_LABELS["ecmwf_ifs025"],
        "_fetched_at": saved_at.isoformat(),
        "_stale_note": om._saved_note(saved_at, rate_limited=True),
    }
    now = datetime(2026, 12, 17, 12, 0, tzinfo=om.IST)
    out = WeatherService._normalize_payload(data, 30.25, 75.65, 10.0, None, now=now)
    assert out.metadata.fetched_at_ist.startswith("2026-12-17 09:10")
    assert "saved at 09:10 IST" in out.metadata.model_note
