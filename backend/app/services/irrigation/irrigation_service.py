"""Irrigation advice from the FAO-56 root-zone water balance (FAO Irrigation & Drainage Paper 56).

    crop water use   ETc = Kc x ET0              (ET0: FAO Penman-Monteith, from Open-Meteo)
    available water  TAW = 1000 (theta_FC - theta_WP) Zr  (soil_service.py, root depth Zr grows with the crop)
    refill point     RAW = p x TAW,  p = p_table + 0.04 (5 - ETc)   (FAO-56 Table 22 / eq. 84)
    daily balance    Dr_i = max(0, Dr_(i-1) - P_eff,i + ETc,i), starting from Dr = 0 after the
                     farmer's last irrigation (soil at field capacity)
    effective rain   P_eff = 0 when rain < 0.2 x ET0 (it evaporates), otherwise all of it, with
                     water beyond field capacity draining away
Irrigate when Dr reaches RAW; the net depth is Dr (refill to field capacity) and the gross depth
is net / application efficiency (flood 0.60, sprinkler 0.75, drip 0.90).

Without the last irrigation date the current soil water is unknown, so only crop water use and
the usual interval between irrigations are given. Paddy is managed by ponded water (PAU), not by
soil depletion.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.services.crop.crop_calendar import (
    IRRIGATION_METHOD_LABELS,
    IRRIGATION_METHODS,
    crop_params,
    fao_stage_and_kc,
    root_depth_m,
)
from app.services.gee.soil_service import available_water_mm
from app.services.open_meteo_client import WeatherDataError, daily_rows, fetch_forecast, source_label

logger = logging.getLogger("agrisense.irrigation")

FORECAST_DAYS = 7
MAX_BALANCE_DAYS = 92          # Open-Meteo past_days limit
NDVI_SOIL, NDVI_FULL = 0.15, 0.90


def canopy_cover(ndvi: Optional[float]) -> Optional[float]:
    """Fractional green canopy cover, Carlson & Ripley (1997): ((NDVI - NDVIsoil) / (NDVIfull - NDVIsoil))^2."""
    if ndvi is None:
        return None
    scaled = min(1.0, max(0.0, (ndvi - NDVI_SOIL) / (NDVI_FULL - NDVI_SOIL)))
    return round(scaled * scaled, 3)


def kc_from_canopy(ndvi: Optional[float], crop_height_m: float = 0.5) -> Optional[float]:
    """FAO-56 eq. 97 basal Kcb from ground cover (Kc_min 0.15, Kcb_full 1.0 + 0.1 h) plus 0.05 for soil evaporation."""
    fc = canopy_cover(ndvi)
    if fc is None:
        return None
    kcb_full = min(1.0 + 0.1 * crop_height_m, 1.20)
    kcb = 0.15 + (kcb_full - 0.15) * min(1.0, 2 * fc, fc ** (1.0 / (1.0 + crop_height_m)))
    return round(kcb + 0.05, 2)


def effective_rain(rain: Optional[float], et0: Optional[float]) -> float:
    if not rain or et0 is None:
        return 0.0
    return 0.0 if rain < 0.2 * et0 else float(rain)


def _gross(net_mm: float, method: Optional[str], area_m2: float) -> Dict[str, Any]:
    if method in IRRIGATION_METHODS:
        eff = IRRIGATION_METHODS[method]
        gross = net_mm / eff
        return {"method": IRRIGATION_METHOD_LABELS[method], "efficiency": eff, "gross_mm": round(gross), "litres": round(gross * area_m2, -2)}
    return {
        "method": None,
        "by_method": [
            {"method": IRRIGATION_METHOD_LABELS[m], "efficiency": e, "gross_mm": round(net_mm / e), "litres": round(net_mm / e * area_m2, -2)}
            for m, e in IRRIGATION_METHODS.items()
        ],
    }


async def _weather(latitude: float, longitude: float, past_days: int) -> tuple[List[Dict[str, Any]], str]:
    data = await fetch_forecast(
        latitude, longitude,
        daily=("et0_fao_evapotranspiration", "precipitation_sum", "precipitation_probability_max"),
        past_days=past_days, forecast_days=FORECAST_DAYS + 1,
    )
    return daily_rows(data), source_label(data)


def _paddy_advice(stage: Optional[Dict[str, Any]], etc_today: Optional[float], etc_7: Optional[float]) -> Dict[str, Any]:
    days = (stage or {}).get("adjusted_days")
    reasons = ["Paddy is grown in ponded water, so advice follows PAU water management rather than soil-moisture depletion."]
    if days is None:
        headline = "Keep the field ponded as recommended for paddy"
    elif days < 15:
        headline = "Keep about 5 cm of standing water while the seedlings establish"
        reasons.append("PAU: keep the field continuously flooded for the first two weeks after transplanting.")
    elif days < 95:
        headline = "Re-flood 2 days after the ponded water has soaked in (alternate wetting and drying)"
        reasons.append("PAU: after establishment, apply the next irrigation two days after ponded water has disappeared. This saves water without yield loss.")
    else:
        headline = "Stop irrigating; the crop is close to harvest"
        reasons.append("PAU: stop irrigation about 15 days before harvest.")
    if etc_today is not None:
        reasons.append(f"Crop water use today about {etc_today:.1f} mm; next 7 days about {etc_7:.0f} mm, plus seepage and percolation losses (often 2-6 mm/day, higher on light soils).")
    return {"status": "paddy_ponding", "headline": headline, "reasons": reasons}


PRE_SOWING_DEPTH_M = 0.30   # seed and early-root zone refilled by a pre-sowing irrigation (rauni)
MAX_SCHEDULE_ROWS = 6


def first_irrigation_schedule(first_days: tuple[int, int], sown_after: date, today: date) -> List[Dict[str, Any]]:
    """For each week of possible sowing dates up to today: when the first irrigation (PAU day range) falls due."""
    rows: List[Dict[str, Any]] = []
    week_start = max(sown_after, today - timedelta(days=7 * MAX_SCHEDULE_ROWS - 1))
    while week_start <= today:
        week_end = min(week_start + timedelta(days=6), today)
        due_from = week_start + timedelta(days=first_days[0])
        due_to = week_end + timedelta(days=first_days[1])
        state = "due_now" if due_from <= today <= due_to else "upcoming" if due_from > today else "passed"
        rows.append({
            "sown_from": week_start.isoformat(),
            "sown_to": week_end.isoformat(),
            "first_irrigation_from": due_from.isoformat(),
            "first_irrigation_to": due_to.isoformat(),
            "state": state,
        })
        week_start = week_end + timedelta(days=1)
    return rows


async def _awaiting_crop_advice(
    base: Dict[str, Any],
    *,
    context: Dict[str, Any],
    latitude: float,
    longitude: float,
    area_m2: float,
    soil: Optional[Dict[str, Any]],
    irrigation_method: Optional[str],
    today: date,
) -> Dict[str, Any]:
    """No crop visible: sowing-time advice for the crop the district grows, never a claim that the field is sown."""
    expected = context.get("expected_crop") or {}
    crop = expected.get("label")
    params = crop_params(crop)
    out: Dict[str, Any] = {
        **base,
        "crop": crop,
        "crop_basis": "district_statistics" if crop else None,
        "crop_probability": expected.get("probability"),
        "sowing_context": context,
        "inputs_missing": ["sowing date"],
    }
    if not context.get("in_sowing_period"):
        nxt = context.get("next_sowing_period") or {}
        reasons = [r for r in (base.get("reasons"), nxt.get("text")) if r]
        if crop:
            reasons.append(expected["basis_text"])
        return {**out, "status": "no_crop", "headline": context.get("headline") or "No crop on the field, so no crop irrigation is needed now.",
                "reasons": reasons}

    season = context.get("season")
    reasons: List[str] = []
    if context.get("visibility_text"):
        reasons.append(context["visibility_text"])

    # 7-day weather: reference crop water use and rain, and what a just-sown crop would use (FAO-56 initial Kc)
    try:
        rows, model_label = await _weather(latitude, longitude, 1)
        out["weather_model"] = model_label
    except WeatherDataError as exc:
        rows = []
        reasons.append(f"Weather forecast unavailable: {exc}")
    kc_ini = params["kc"][0] if params else None
    daily = []
    for row in rows:
        day = date.fromisoformat(row["date"])
        if day < today:
            continue
        et0, rain = row.get("et0_fao_evapotranspiration"), row.get("precipitation_sum")
        daily.append({
            "date": row["date"],
            "forecast": True,
            "et0_mm": round(et0, 2) if et0 is not None else None,
            "rain_mm": round(rain, 1) if rain is not None else None,
            "rain_probability_pct": row.get("precipitation_probability_max"),
            "kc": kc_ini,
            "kc_basis": f"FAO-56 initial Kc for just-sown {crop.lower()}" if kc_ini is not None else None,
            "etc_mm": round(kc_ini * et0, 2) if kc_ini is not None and et0 is not None else None,
            "effective_rain_mm": round(effective_rain(rain, et0), 1),
        })
    next7 = daily[:FORECAST_DAYS]
    if next7:
        etc_7 = sum(d["etc_mm"] for d in next7 if d["etc_mm"] is not None) if kc_ini is not None else None
        out["daily"] = next7
        out["water_use"] = {
            "etc_today_mm": next7[0]["etc_mm"],
            "etc_7day_mm": round(etc_7, 1) if etc_7 is not None else None,
            "et0_7day_mm": round(sum(d["et0_mm"] or 0 for d in next7), 1),
            "rain_7day_mm": round(sum(d["rain_mm"] or 0 for d in next7), 1),
            "effective_rain_7day_mm": round(sum(d["effective_rain_mm"] for d in next7), 1),
            "kc_today": kc_ini,
            "kc_basis": next7[0]["kc_basis"],
        }

    first_days = (params or {}).get("first_irrigation_days")
    if params and params.get("water_method") == "ponded":
        headline = f"{season} sowing time: no crop visible yet. Paddy is transplanted into a puddled, flooded field."
        reasons.append("PAU: keep about 5 cm of standing water for the first two weeks after transplanting, then re-flood 2 days after the ponded water has soaked in.")
    elif first_days:
        sown_after = date.fromisoformat(context.get("likely_sown_after") or context["sowing_period"]["start_date"])
        out["first_irrigation_by_sowing_date"] = first_irrigation_schedule(first_days, sown_after, today)
        headline = (f"{season} sowing time: no crop visible yet. If you have sown {crop.lower()}, "
                    f"give the first irrigation {first_days[0]}-{first_days[1]} days after sowing.")
        reasons.append(
            f"PAU recommends the first irrigation of {crop.lower()} at crown root initiation, {first_days[0]}-{first_days[1]} days after sowing; "
            "it is needed for root development even when the soil still holds water. Cool weather can delay it by a few days."
        )
    else:
        headline = f"{season} sowing time: no crop visible yet. Tell us the crop and sowing date for an irrigation schedule."

    if soil is not None and params and params.get("water_method") != "ponded":
        net = round(available_water_mm(soil["profile"], PRE_SOWING_DEPTH_M))
        if net >= 1:
            out["pre_sowing"] = {
                "depth_m": PRE_SOWING_DEPTH_M,
                "net_mm": net,
                **_gross(net, irrigation_method, area_m2),
                "texture": soil.get("texture_topsoil"),
                "source": soil.get("source"),
            }
            reasons.append(
                f"Not sown yet and the topsoil is too dry to sow? A pre-sowing irrigation (rauni) of up to about {net} mm (net) refills "
                f"the top {PRE_SOWING_DEPTH_M * 100:.0f} cm of this soil (soil map, 250 m)."
            )
    if crop:
        reasons.append(f"Expected crop: {expected['basis_text']}")
    reasons.append("Tell us the crop and sowing date for an exact schedule from the soil water balance.")
    return {**out, "status": "sowing_period", "headline": headline, "reasons": reasons}


_CROP_BASIS_TEXT = {
    "district_statistics": "from district statistics",
    "satellite_and_statistics": "from satellite images and district statistics",
}
_SOWING_BASIS_TEXT = {"satellite_estimate": "satellite estimate", "farmer": "from you"}


def _fmt_day(value: Any) -> str:
    """'2026-11-27' -> '27 Nov 2026' for reason text; anything unparseable is shown as given."""
    try:
        return date.fromisoformat(str(value)[:10]).strftime("%d %b %Y")
    except ValueError:
        return str(value)


async def irrigation_advice(**kwargs: Any) -> Dict[str, Any]:
    """FAO-56 advice; when it rests on a crop the farmer has not confirmed, the first reason says so."""
    result = await _irrigation_advice(**kwargs)
    crop, basis, stage = kwargs.get("crop"), kwargs.get("crop_basis"), kwargs.get("stage") or {}
    crop_specific = str((result.get("water_use") or {}).get("kc_basis") or "").startswith("FAO-56 Kc") or result.get("status") == "paddy_ponding"
    if crop and crop_specific and basis != "farmer_confirmed":
        sowing = stage.get("sowing_date")
        sowing_text = f" sown around {_fmt_day(sowing)} ({_SOWING_BASIS_TEXT.get(stage.get('sowing_date_basis'), 'estimated')})" if sowing else ""
        result["assumption"] = (
            f"This advice assumes the crop is {crop.lower()} ({_CROP_BASIS_TEXT.get(basis, 'estimated')}){sowing_text}. "
            "If that is wrong, confirm the crop and sowing date on the Crop page."
        )
        result["reasons"] = [result["assumption"]] + list(result.get("reasons") or [])
    return result


async def _irrigation_advice(
    *,
    latitude: float,
    longitude: float,
    area_m2: float,
    crop: Optional[str],
    crop_basis: Optional[str],
    stage: Optional[Dict[str, Any]],
    cycle_result: Dict[str, Any],
    latest_ndvi: Optional[float],
    soil: Optional[Dict[str, Any]],
    last_irrigation_date: Optional[str],
    irrigation_method: Optional[str],
    today: date,
    sowing_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    params = crop_params(crop)
    status = cycle_result.get("status")
    sowing = date.fromisoformat(stage["sowing_date"]) if stage and stage.get("sowing_date") else None
    missing: List[str] = []
    base: Dict[str, Any] = {
        "crop": crop,
        "crop_basis": crop_basis,
        "method_text": "FAO-56 root-zone water balance: crop water use (Kc x ET0) against the soil's available water.",
        "last_irrigation_date": last_irrigation_date,
        "irrigation_method": irrigation_method,
    }

    previous_harvest = (cycle_result.get("previous") or {}).get("harvest_date")
    farmer_sowed_after_harvest = (
        crop_basis == "farmer_confirmed" and sowing is not None
        and status in ("harvested", "no_crop")
        and (previous_harvest is None or sowing > date.fromisoformat(previous_harvest))
    )
    if status in ("harvested", "no_crop", "water") and not farmer_sowed_after_harvest:
        if status != "water" and sowing_context:
            return await _awaiting_crop_advice(
                base, context=sowing_context, latitude=latitude, longitude=longitude, area_m2=area_m2,
                soil=soil, irrigation_method=irrigation_method, today=today,
            )
        return {**base, "status": "no_crop", "headline": "No crop on the field, so no crop irrigation is needed now.",
                "reasons": [cycle_result.get("status_text", "")]}

    balance_days = 30
    last_irr = date.fromisoformat(last_irrigation_date) if last_irrigation_date else None
    if last_irr:
        balance_days = (today - last_irr).days + 1
    try:
        rows, model_label = await _weather(latitude, longitude, min(MAX_BALANCE_DAYS, max(1, balance_days)))
    except WeatherDataError as exc:
        return {**base, "status": "not_available", "headline": "Irrigation advice unavailable: weather data could not be loaded.", "reasons": [str(exc)]}
    base["weather_model"] = model_label

    ratio = ((stage or {}).get("thermal_time") or {}).get("ratio") or 1.0

    def kc_on(day: date) -> tuple[Optional[float], Optional[str], Optional[float]]:
        if params and sowing:
            adjusted = max(0.0, (day - sowing).days * ratio)
            fao, kc = fao_stage_and_kc(params, adjusted)
            return kc, f"FAO-56 Kc for {crop.lower()} ({fao.lower()})", root_depth_m(params, adjusted)
        kc = kc_from_canopy(latest_ndvi)
        return kc, "estimated from green canopy cover (FAO-56 eq. 97)", None

    daily = []
    for row in rows:
        day = date.fromisoformat(row["date"])
        et0 = row.get("et0_fao_evapotranspiration")
        rain = row.get("precipitation_sum")
        kc, kc_basis, zr = kc_on(day)
        daily.append({
            "date": row["date"],
            "forecast": day >= today,
            "et0_mm": round(et0, 2) if et0 is not None else None,
            "rain_mm": round(rain, 1) if rain is not None else None,
            "rain_probability_pct": row.get("precipitation_probability_max"),
            "kc": round(kc, 2) if kc is not None else None,
            "kc_basis": kc_basis,
            "etc_mm": round(kc * et0, 2) if kc is not None and et0 is not None else None,
            "effective_rain_mm": round(effective_rain(rain, et0), 1),
            "root_depth_m": round(zr, 2) if zr is not None else None,
        })

    future = [d for d in daily if d["forecast"]]
    today_row = future[0] if future else None
    next7 = future[:FORECAST_DAYS]
    etc_today = today_row["etc_mm"] if today_row else None
    etc_7 = sum(d["etc_mm"] for d in next7 if d["etc_mm"] is not None) if next7 else None
    rain_7 = sum(d["rain_mm"] or 0 for d in next7)
    eff_rain_7 = sum(d["effective_rain_mm"] for d in next7)
    water_use = {
        "etc_today_mm": etc_today,
        "etc_7day_mm": round(etc_7, 1) if etc_7 is not None else None,
        "rain_7day_mm": round(rain_7, 1),
        "effective_rain_7day_mm": round(eff_rain_7, 1),
        "net_need_7day_mm": round(max(0.0, (etc_7 or 0) - eff_rain_7), 1) if etc_7 is not None else None,
        "kc_today": today_row["kc"] if today_row else None,
        "kc_basis": today_row["kc_basis"] if today_row else None,
    }
    base["water_use"] = water_use
    base["daily"] = daily

    if params and params["water_method"] == "ponded":
        return {**base, **_paddy_advice(stage, etc_today, etc_7)}

    if not params or not sowing:
        if not crop or crop_basis != "farmer_confirmed":
            missing.append("crop and sowing date")
        return {**base, "status": "water_use_only", "inputs_missing": missing,
                "headline": f"Estimated crop water use: {etc_today:.1f} mm today, {etc_7:.0f} mm over 7 days." if etc_today is not None and etc_7 is not None else "Crop water use could not be estimated.",
                "reasons": ["Confirm the crop and sowing date to get the soil water balance and an irrigation date."]}

    if soil is None:
        return {**base, "status": "water_use_only", "inputs_missing": ["soil data"],
                "headline": f"Estimated crop water use: {etc_today:.1f} mm today." if etc_today is not None else "Crop water use could not be estimated.",
                "reasons": ["Soil water-holding capacity is unavailable, so the refill point cannot be computed."]}

    def taw_raw(d: Dict[str, Any]) -> tuple[float, float]:
        taw = available_water_mm(soil["profile"], d["root_depth_m"])
        p = min(0.8, max(0.1, params["p"] + 0.04 * (5.0 - (d["etc_mm"] or 0.0))))
        return taw, p * taw

    t_today = today_row or daily[-1]
    taw_now, raw_now = taw_raw(t_today)
    mean_etc = (etc_7 / len(next7)) if etc_7 and next7 else None
    interval = round(raw_now / mean_etc) if mean_etc else None
    water_use["refill_interval_days"] = interval
    soil_summary = {
        "texture": soil.get("texture_topsoil"),
        "root_depth_m": t_today["root_depth_m"],
        "taw_mm": round(taw_now),
        "raw_mm": round(raw_now),
        "source": soil.get("source"),
        "note": soil.get("note"),
    }
    base["soil"] = soil_summary

    # PAU stage rule: the first irrigation of wheat at crown root initiation is needed whatever the soil water.
    first_window = params.get("first_irrigation_days")
    adjusted_today = (stage or {}).get("adjusted_days")
    first_irrigation_due = (
        first_window is not None and adjusted_today is not None
        and first_window[0] <= adjusted_today <= first_window[1] + 10
        and last_irr is not None and last_irr < sowing + timedelta(days=first_window[0] - 7)
    )
    first_irrigation_note = (
        f"PAU recommends the first irrigation of {crop.lower()} at crown root initiation, about 3 weeks after sowing "
        f"(day {first_window[0]}-{first_window[1]}); it is needed for root development even when the soil still holds water."
        if first_window else None
    )
    first_irrigation: Optional[Dict[str, Any]] = None
    first_done = last_irr is not None and last_irr >= sowing + timedelta(days=first_window[0] - 7) if first_window else False
    if first_window and adjusted_today is not None and adjusted_today <= first_window[1] + 10 and not first_done:
        # calendar dates of crown root initiation: stage days run at this season's temperature-adjusted pace
        due_from = sowing + timedelta(days=round(first_window[0] / ratio))
        due_to = sowing + timedelta(days=round(first_window[1] / ratio))
        first_irrigation = {
            "from": due_from.isoformat(),
            "to": due_to.isoformat(),
            "state": "upcoming" if adjusted_today < first_window[0] - 3 else "due_now",
            "stage": "Crown root initiation (CRI)",
        }
        base["first_irrigation"] = first_irrigation

    if not last_irr or (today - last_irr).days > MAX_BALANCE_DAYS:
        if last_irr:
            missing.append("a last irrigation date within the past 3 months")
        else:
            missing.append("last irrigation date")
        reasons = ["Enter the date of your last irrigation to get the date and amount for the next one."]
        if interval:
            reasons.append(
                f"For reference: after a full irrigation the root zone ({t_today['root_depth_m']:.2f} m) holds about {raw_now:.0f} mm "
                f"the crop can use before stress starts. At today's use of {mean_etc:.1f} mm/day that would last about {interval} days; "
                f"the crop uses more water as it grows and the weather warms, so later intervals are shorter."
            )
        headline = (f"Estimated crop water use: {etc_today:.1f} mm today, {etc_7:.0f} mm over the next 7 days."
                    if etc_today is not None and etc_7 is not None else "Crop water use could not be estimated.")
        if first_irrigation and first_irrigation["state"] == "due_now":
            headline = f"If not yet done, give the first irrigation now (crown root initiation, day {first_window[0]}-{first_window[1]} after sowing)."
            reasons.insert(0, first_irrigation_note)
        elif first_irrigation:
            due_from, due_to = date.fromisoformat(first_irrigation["from"]), date.fromisoformat(first_irrigation["to"])
            headline = (f"First irrigation due {due_from.strftime('%d %b')} to {due_to.strftime('%d %b')} "
                        f"(crown root initiation, day {first_window[0]}-{first_window[1]} after sowing).")
            reasons.insert(0, first_irrigation_note)
        return {**base, "status": "water_use_only", "inputs_missing": missing, "headline": headline, "reasons": reasons}

    # Daily balance from the day after the last irrigation
    depletion = 0.0
    first_need: Optional[Dict[str, Any]] = None
    rain_before_need: List[Dict[str, Any]] = []
    for d in daily:
        day = date.fromisoformat(d["date"])
        if day <= last_irr:
            d["depletion_mm"] = None
            continue
        if d["etc_mm"] is None:
            d["depletion_mm"] = None
            continue
        if d["forecast"] and first_need is None and (d["rain_mm"] or 0) >= 5:
            rain_before_need.append(d)
        depletion = max(0.0, depletion - d["effective_rain_mm"] + d["etc_mm"])
        taw, raw = taw_raw(d)
        depletion = min(depletion, taw)
        d["depletion_mm"] = round(depletion, 1)
        d["raw_mm"] = round(raw, 1)
        d["taw_mm"] = round(taw, 1)
        if first_need is None and depletion >= raw:
            first_need = d

    past_rows = [d for d in daily if not d["forecast"] and d.get("depletion_mm") is not None]
    dr_now = past_rows[-1]["depletion_mm"] if past_rows else 0.0
    ks = 1.0 if dr_now <= raw_now else max(0.0, (taw_now - dr_now) / (taw_now - raw_now))
    balance = {
        "depletion_mm": dr_now,
        "depletion_pct_of_taw": round(dr_now / taw_now * 100) if taw_now else None,
        "taw_mm": round(taw_now),
        "raw_mm": round(raw_now),
        "ks": round(ks, 2),
        "as_of": past_rows[-1]["date"] if past_rows else last_irr.isoformat(),
    }
    base["water_balance"] = balance

    reasons = [
        f"Since your last irrigation on {last_irrigation_date}, the crop has used about {dr_now:.0f} mm of the {raw_now:.0f} mm it can take from the soil before stress starts.",
    ]
    if stage and stage.get("critical_stage"):
        reasons.append(f"{stage['stage']} is a stage where water shortage reduces yield most (PAU).")

    if first_irrigation_due:
        net = max(dr_now, 0.0)
        return {**base, "status": "irrigate_now", "inputs_missing": missing,
                "headline": f"Irrigate now: first irrigation at crown root initiation (day {first_window[0]}-{first_window[1]} after sowing).",
                "recommendation": {"date": today.isoformat(), "in_days": 0, "net_mm": round(net) if net >= 1 else None,
                                   **(_gross(net, irrigation_method, area_m2) if net >= 1 else {})},
                "reasons": [first_irrigation_note] + reasons}

    if first_need is not None:
        need_day = date.fromisoformat(first_need["date"])
        in_days = (need_day - today).days
        net = first_need["depletion_mm"]
        if in_days <= 0:
            status_key, headline = "irrigate_now", f"Irrigate now: about {net:.0f} mm needed to refill the root zone."
        else:
            status_key, headline = "irrigate_soon", f"Irrigate in {in_days} day{'s' if in_days != 1 else ''} (around {need_day.strftime('%d %b')}): about {net:.0f} mm needed."
        recommendation = {"date": first_need["date"], "in_days": max(0, in_days), "net_mm": round(net), **_gross(net, irrigation_method, area_m2)}
        if rain_before_need:
            r = rain_before_need[0]
            reasons.append(f"{r['rain_mm']:.0f} mm of rain is forecast on {r['date']} ({r['rain_probability_pct'] or '?'}% chance) and is already counted; recheck after the rain.")
    else:
        last_day = next7[-1]["date"] if next7 else None
        status_key = "not_needed"
        headline = f"No irrigation needed in the next {FORECAST_DAYS} days."
        recommendation = None
        if rain_7 >= 5:
            reasons.append(f"About {rain_7:.0f} mm of rain is forecast in the next 7 days.")
        reasons.append(f"Soil water stays above the refill point until at least {last_day}.")

    return {**base, "status": status_key, "headline": headline, "recommendation": recommendation, "reasons": reasons, "inputs_missing": missing}
