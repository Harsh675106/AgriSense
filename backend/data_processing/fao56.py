"""FAO-56 reference evapotranspiration (Allen et al. 1998, FAO Irrigation and Drainage Paper 56), daily.

Implements the Penman-Monteith equation (FAO-56 eq. 6) with eqs. 7, 8, 11-13, 17, 19, 21-25, 37-39.
Checked against FAO-56 Example 18 (Brussels, 6 July): ET0 = 3.9 mm/day (tests/test_punjab_datasets.py).
"""
from __future__ import annotations

import math
from typing import Optional

SIGMA = 4.903e-9      # Stefan-Boltzmann, MJ K-4 m-2 day-1
GSC = 0.0820          # solar constant, MJ m-2 min-1


def sat_vp(t_c: float) -> float:
    """Saturation vapour pressure e°(T), kPa (eq. 11)."""
    return 0.6108 * math.exp(17.27 * t_c / (t_c + 237.3))


def actual_vp_from_rh_mean(rh_mean: float, t_max: float, t_min: float) -> float:
    """ea from mean relative humidity (eq. 19)."""
    return rh_mean / 100.0 * (sat_vp(t_max) + sat_vp(t_min)) / 2.0


def extraterrestrial_radiation(lat_deg: float, doy: int) -> float:
    """Ra, MJ m-2 day-1 (eqs. 21, 23-25)."""
    phi = math.radians(lat_deg)
    dr = 1 + 0.033 * math.cos(2 * math.pi * doy / 365)
    delta = 0.409 * math.sin(2 * math.pi * doy / 365 - 1.39)
    ws = math.acos(max(-1.0, min(1.0, -math.tan(phi) * math.tan(delta))))
    return 24 * 60 / math.pi * GSC * dr * (ws * math.sin(phi) * math.sin(delta) + math.cos(phi) * math.cos(delta) * math.sin(ws))


def et0_penman_monteith(
    *, t_max: float, t_min: float, ea_kpa: float, u2_ms: float, rs_mj: float, lat_deg: float, doy: int,
    elevation_m: float, pressure_kpa: Optional[float] = None,
) -> float:
    """Daily grass reference ET0, mm/day. Soil heat flux G = 0 for daily steps (eq. 42)."""
    t_mean = (t_max + t_min) / 2.0
    delta = 4098 * sat_vp(t_mean) / (t_mean + 237.3) ** 2                       # eq. 13
    p = pressure_kpa if pressure_kpa else 101.3 * ((293 - 0.0065 * elevation_m) / 293) ** 5.26   # eq. 7
    gamma = 0.665e-3 * p                                                          # eq. 8
    es = (sat_vp(t_max) + sat_vp(t_min)) / 2.0                                    # eq. 12
    ra = extraterrestrial_radiation(lat_deg, doy)
    rso = (0.75 + 2e-5 * elevation_m) * ra                                        # eq. 37
    rns = (1 - 0.23) * rs_mj                                                      # eq. 38
    ratio = min(1.0, rs_mj / rso) if rso > 0 else 1.0
    rnl = SIGMA * ((t_max + 273.16) ** 4 + (t_min + 273.16) ** 4) / 2 * (0.34 - 0.14 * math.sqrt(max(ea_kpa, 0.0))) * (1.35 * ratio - 0.35)  # eq. 39
    rn = rns - rnl
    num = 0.408 * delta * rn + gamma * 900.0 / (t_mean + 273.0) * u2_ms * (es - ea_kpa)
    den = delta + gamma * (1 + 0.34 * u2_ms)
    return max(0.0, num / den)
