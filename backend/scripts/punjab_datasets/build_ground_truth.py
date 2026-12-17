"""Build backend/data/crop_ground_truth.csv from genuine farmer entries in the AgriSense database.

Only fields where a farmer (app user) entered a crop or a sowing date are included. Nothing is synthesised:
if there are no entries, the file has a header only. Entries are NOT independently verified (no field visit),
so verification_status says so. Coordinates are rounded to 0.01 degree (~1 km) for privacy, and no names are stored.
Reads the database only (never writes).

Run from backend/:  python scripts/punjab_datasets/build_ground_truth.py
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from data_processing import datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, write_csv  # noqa: E402
from data_processing.district_mapping import district_at  # noqa: E402
from data_processing.source_tracking import SOURCES  # noqa: E402

COLUMNS = [
    "record_id", "field_id", "state", "district", "village", "latitude", "longitude", "field_area_hectares", "crop_name",
    "crop_variety", "season", "sowing_date", "emergence_date", "vegetative_date", "flowering_date", "maturity_date",
    "harvest_date", "soil_type", "irrigation_method", "observation_date", "observed_growth_stage", "observation_method",
    "farmer_confirmed", "verification_status", "source_name", "source_url", "data_type", "last_updated",
    "last_irrigation_date", "coordinate_precision",
]


def _season(sowing):
    if not sowing:
        return None
    m = sowing.month
    return "Rabi" if m >= 10 or m <= 2 else "Kharif" if 4 <= m <= 9 else "Zaid"


def main() -> None:
    from app.core.database import SessionLocal
    from app.models.user import User  # noqa: F401  (mapper registry)
    from app.models.analysis import AnalysisResult  # noqa: F401
    from app.models.field import Field

    rows = []
    db = SessionLocal()
    try:
        fields = db.query(Field).filter((Field.confirmed_crop.isnot(None)) | (Field.sowing_date.isnot(None))).all()
        for i, f in enumerate(sorted(fields, key=lambda x: x.field_id), 1):
            rows.append({
                "record_id": f"GT-{i:05d}", "field_id": f.field_id, "state": "Punjab",
                "district": district_at(f.longitude, f.latitude), "village": None,
                "latitude": round(f.latitude, 2), "longitude": round(f.longitude, 2),
                "field_area_hectares": round(f.area_hectares, 3) if f.area_hectares else None,
                "crop_name": f.confirmed_crop, "crop_variety": None, "season": _season(f.sowing_date),
                "sowing_date": f.sowing_date.isoformat() if f.sowing_date else None,
                "irrigation_method": f.irrigation_method,
                "last_irrigation_date": f.last_irrigation_date.isoformat() if f.last_irrigation_date else None,
                "observation_date": f.farm_info_updated_at.date().isoformat() if f.farm_info_updated_at else None,
                "observation_method": "Farmer entry in the AgriSense app (Farm details form)",
                "farmer_confirmed": True,
                "verification_status": "unverified: entered by the app user, not checked by a field visit",
                "source_name": SOURCES["AGRISENSE_APP"]["name"], "source_url": None,
                "data_type": "farmer_reported", "last_updated": TODAY,
                "coordinate_precision": "rounded to 0.01 degree (~1 km)",
            })
    finally:
        db.close()
    target = datasets_dir() / "crop_ground_truth.csv"
    print(f"{target.name}: {write_csv(target, COLUMNS, rows)} genuine farmer-entered records")


if __name__ == "__main__":
    main()
