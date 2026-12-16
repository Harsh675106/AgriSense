"""Punjab sowing calendar: what a field with no visible crop is most likely waiting for.

A newly sown crop cannot be seen from space for its first two to three weeks: green cover (NDVI) stays at
bare-soil level until the seedlings cover enough ground. So a bare field during a sowing period is often already
sown. This module says which sowing period a date falls in and which crops the district grows in that season.
It never claims that the field itself is sown; the farmer confirms that.

Sowing periods in Punjab
  * Rabi: wheat is sown from the last week of October to mid-November (timely), and late-sown varieties until
    the end of December (PAU Package of Practices for Rabi crops). Mustard and potato are sown in October.
  * Kharif: cotton is sown from mid-April to mid-May (PAU Package of Practices for Kharif crops). Paddy is
    transplanted from the June date that the Punjab government notifies each year under the Punjab Preservation
    of Subsoil Water Act, 2009, until the end of July.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.services.analysis.district_crop_prior_service import DistrictCropPriorService

# A crop sown longer ago than this before a clear image normally already shows on it (NDVI rising from bare soil).
VISIBLE_AFTER_DAYS = 21

SOWING_PERIODS: List[Dict[str, Any]] = [
    {
        "season": "Rabi",
        "start": (10, 15),
        "end": (12, 31),
        "text": "Rabi sowing time in Punjab: wheat is sown from late October to mid-November, and late-sown varieties until the end of December (PAU).",
    },
    {
        "season": "Kharif",
        "start": (4, 15),
        "end": (7, 31),
        "text": "Kharif sowing time in Punjab: cotton is sown from mid-April to mid-May, and paddy is transplanted in June and July (from the date the Punjab government notifies).",
    },
]


def season_label(season: str, on: date) -> str:
    if season == "Rabi":
        first = on.year if on.month >= 7 else on.year - 1
        return f"Rabi {first}-{str(first + 1)[-2:]}"
    return f"{season} {on.year}"


def _period_dates(period: Dict[str, Any], year: int) -> tuple[date, date]:
    return date(year, *period["start"]), date(year, *period["end"])


def current_sowing_period(today: date) -> Optional[Dict[str, Any]]:
    """The sowing period today falls in, extended by the weeks a crop sown on its last day stays invisible."""
    for period in SOWING_PERIODS:
        for year in (today.year, today.year - 1):
            start, end = _period_dates(period, year)
            if start <= today <= end + timedelta(days=VISIBLE_AFTER_DAYS):
                return {**period, "start_date": start.isoformat(), "end_date": end.isoformat()}
    return None


def next_sowing_period(today: date) -> Dict[str, Any]:
    candidates = []
    for period in SOWING_PERIODS:
        for year in (today.year, today.year + 1):
            start, end = _period_dates(period, year)
            if start > today:
                candidates.append((start, end, period))
                break
    start, end, period = min(candidates, key=lambda c: c[0])
    return {**period, "start_date": start.isoformat(), "end_date": end.isoformat(), "in_days": (start - today).days}


def expected_crop(district: str, season: str) -> Optional[Dict[str, Any]]:
    """The district's crop shares for the season (official statistics), as the expectation for a bare field."""
    prior = DistrictCropPriorService.distribution(district, season)
    if not prior or not prior.get("shares"):
        return None
    ranked = list(prior["shares"].items())
    label, share = ranked[0]
    years = prior["years"]
    return {
        "label": label,
        "probability": round(share, 3),
        "basis": "district_statistics",
        "basis_text": (
            f"{share * 100:.1f}% of {district}'s {season} crop area is {label.lower()} "
            f"(DES/UPAg {years[0]} to {years[-1]}). Not yet seen on your field."
        ),
        "alternatives": [{"label": c, "probability": round(p, 3)} for c, p in ranked[1:4] if p >= 0.001],
        "season": season,
        "statistics": {"years": years, "source": prior["data_source"], "shares": prior["shares"]},
    }


def awaiting_crop_context(today: date, district: str, latest_image: Optional[str], cycles: Dict[str, Any]) -> Dict[str, Any]:
    """Context for a field with no crop visible now: sowing period, expected crop, and what the images can rule out."""
    period = current_sowing_period(today)
    previous = cycles.get("previous") or {}
    harvest = previous.get("harvest_date")
    context: Dict[str, Any] = {
        "in_sowing_period": period is not None,
        "previous_harvest_date": harvest,
        "latest_image_date": latest_image,
    }
    if period:
        season = period["season"]
        context.update(
            season=season,
            season_label=season_label(season, today),
            sowing_period={"start_date": period["start_date"], "end_date": period["end_date"], "text": period["text"]},
            expected_crop=expected_crop(district, season),
        )
        if latest_image:
            # A crop sown well before the latest clear image would normally already show on it.
            earliest = date.fromisoformat(latest_image) - timedelta(days=VISIBLE_AFTER_DAYS)
            if harvest:
                earliest = max(earliest, date.fromisoformat(harvest))
            earliest = max(earliest, date.fromisoformat(period["start_date"]))
            context["likely_sown_after"] = earliest.isoformat()
            context["visibility_text"] = (
                f"A new crop shows from space about 2-3 weeks after sowing. The latest clear image ({date.fromisoformat(latest_image).strftime('%d %b')}) shows "
                f"bare soil, so if you have sown, it was most likely after {earliest.strftime('%d %b')}."
            )
        context["headline"] = f"{season} sowing time: no crop is visible on the field yet."
    else:
        nxt = next_sowing_period(today)
        context.update(
            season=None,
            next_sowing_period={"season": nxt["season"], "start_date": nxt["start_date"], "in_days": nxt["in_days"], "text": nxt["text"]},
            expected_crop=expected_crop(district, nxt["season"]),
            headline=f"No crop on the field now. The next sowing period ({nxt['season']}) starts in about {nxt['in_days']} days.",
        )
    return context
