"""Punjab cropping-season calendar (deterministic; no AI involved).

    Kharif: June-October (paddy, cotton, maize)
    Rabi:   November-March (wheat, mustard, potato); labelled with both years, e.g. Rabi 2026-27
    April-May: Rabi harvest and summer (Zaid) crops

This is the calendar season for a date. A particular field's crop season comes from its own
satellite crop cycle (see the crop analysis), which can start earlier or later.
"""
from __future__ import annotations

import datetime
from typing import Any, Dict


class SeasonService:
    @staticmethod
    def season_for(target: datetime.date) -> Dict[str, Any]:
        month, year = target.month, target.year
        if 6 <= month <= 10:
            season_type, name = "Kharif", f"Kharif {year}"
            description = "Monsoon season (June-October): paddy, cotton and maize."
        elif month in (11, 12):
            season_type, name = "Rabi", f"Rabi {year}-{str(year + 1)[-2:]}"
            description = "Winter season (November-March): wheat, mustard and potato."
        elif month <= 3:
            season_type, name = "Rabi", f"Rabi {year - 1}-{str(year)[-2:]}"
            description = "Winter season (November-March): wheat, mustard and potato."
        else:
            season_type, name = "Zaid", f"Rabi harvest / Zaid {year}"
            description = "April-May: wheat harvest and short summer (Zaid) crops such as moong and spring maize."
        return {
            "season_name": name,
            "season_type": season_type,
            "year": str(year),
            "description": description,
            "source": "punjab_calendar",
            "date": target.isoformat(),
        }

    @classmethod
    async def get_current_season(cls, for_date: str | None = None) -> Dict[str, Any]:
        target = datetime.date.fromisoformat(for_date) if for_date else datetime.date.today()
        return cls.season_for(target)
