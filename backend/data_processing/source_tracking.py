"""Source registry: every source a Punjab CSV row can cite, with its provenance.

`SOURCES` is the single list; `write_registry()` writes backend/data/source_registry.json and adds,
for each source, the CSV files whose `source_name` column cites it. Data types follow one vocabulary:
  official_statistics   published by a government statistics office
  official_recommendation  published agronomic recommendation (PAU Package of Practices)
  scientific_reference  peer-reviewed or FAO technical reference values
  reanalysis            model / satellite-derived gridded weather (not station measurements)
  remotely_sensed       derived from satellite images by this project
  digital_soil_map      machine-learning soil map prediction
  calculated            computed by this project from other sources with a stated method
  farmer_reported       entered by a farmer / app user
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Dict, List

from data_processing import datasets_dir
from data_processing.data_cleaning import read_csv

RETRIEVED = "2026-12-17"

SOURCES: Dict[str, Dict[str, Any]] = {
    "DES_APY": {
        "name": "DES Area, Production & Yield (APY) statistics",
        "publisher": "Directorate of Economics & Statistics, Ministry of Agriculture & Farmers Welfare, Government of India",
        "url": "https://data.desagri.gov.in/website/crops-apy-report-web",
        "publication_year": "2014-15 to 2022-23 final estimates (portal, accessed Nov 2026) and 1997-98 to 2013-14 (accessed Dec 2026)",
        "retrieved": "2026-11-15 and 2026-12-17",
        "licence": "Government of India statistics; no licence stated on the portal",
        "coverage": "Punjab, district level, as published for each year",
        "data_type": "official_statistics",
    },
    "UPAG_APY": {
        "name": "UPAg Complete APY Dataset (District Level)",
        "publisher": "Unified Portal for Agricultural Statistics, DA&FW, Government of India",
        "url": "https://www.upag.gov.in/dash-reports/desdistrictwisecompletedatasetreport",
        "publication_year": "2023-24 and 2024-25 final estimates",
        "retrieved": "2026-11-15",
        "licence": "Government of India statistics; no licence stated on the portal",
        "coverage": "Punjab, district level",
        "data_type": "official_statistics",
    },
    "PAU_POP_RABI": {
        "name": "PAU Package of Practices for Crops of Punjab - Rabi 2025-26",
        "publisher": "Punjab Agricultural University, Ludhiana",
        "url": "https://www.pau.edu/content/ccil/pf/pp_rabi.pdf",
        "publication_year": "2025 (Vol. 42 No. 2, August 2025)",
        "retrieved": RETRIEVED,
        "licence": "Copyright PAU; only factual values (dates, durations) are cited, with page numbers",
        "coverage": "Punjab (state-wide recommendations; regional restrictions noted per row)",
        "data_type": "official_recommendation",
    },
    "PAU_POP_KHARIF": {
        "name": "PAU Package of Practices for Kharif Crops of Punjab - Kharif 2026",
        "publisher": "Punjab Agricultural University, Ludhiana",
        "url": "https://www.pau.edu/content/ccil/pf/pp_kharif.pdf",
        "publication_year": "2026 (Vol. 43, March 2026)",
        "retrieved": RETRIEVED,
        "licence": "Copyright PAU; only factual values (dates, durations) are cited, with page numbers",
        "coverage": "Punjab (state-wide recommendations; regional restrictions noted per row)",
        "data_type": "official_recommendation",
    },
    "PAU_POP_VEG": {
        "name": "PAU Package of Practices for Cultivation of Vegetables (2021)",
        "publisher": "Punjab Agricultural University, Ludhiana",
        "url": "https://www.pau.edu/content/ccil/pf/pp_veg.pdf",
        "publication_year": "2021",
        "retrieved": RETRIEVED,
        "licence": "Copyright PAU; only factual values are cited",
        "coverage": "Punjab",
        "data_type": "official_recommendation",
    },
    "FAO56": {
        "name": "FAO Irrigation and Drainage Paper 56: Crop evapotranspiration (Allen, Pereira, Raes & Smith, 1998)",
        "publisher": "Food and Agriculture Organization of the United Nations",
        "url": "https://www.fao.org/3/x0490e/x0490e00.htm",
        "publication_year": "1998",
        "retrieved": RETRIEVED,
        "licence": "Copyright FAO; table values cited",
        "coverage": "General (crop coefficients, stage lengths, root depths, depletion fractions)",
        "data_type": "scientific_reference",
    },
    "NASA_POWER": {
        "name": "NASA POWER daily point data (community AG), MERRA-2 meteorology and CERES/FLASHFlux solar radiation",
        "publisher": "NASA Langley Research Center, Prediction Of Worldwide Energy Resources (POWER) Project",
        "url": "https://power.larc.nasa.gov/api/temporal/daily/point",
        "publication_year": "continuously updated",
        "retrieved": RETRIEVED,
        "licence": "Free and open; cite the NASA POWER Project",
        "coverage": "One point per Punjab district, daily, 2022-01-01 onward; ~0.5 x 0.625 degree grid",
        "data_type": "reanalysis",
    },
    "SOILGRIDS2": {
        "name": "SoilGrids 2.0 (Poggio et al. 2021, SOIL 7: 217-240), 250 m, via the Earth Engine community catalog",
        "publisher": "ISRIC - World Soil Information",
        "url": "https://gee-community-catalog.org/projects/isric/",
        "publication_year": "2021",
        "retrieved": RETRIEVED,
        "licence": "CC-BY 4.0",
        "coverage": "Punjab, ~2 km grid of points, 0-100 cm",
        "data_type": "digital_soil_map",
    },
    "SAXTON_RAWLS_2006": {
        "name": "Saxton & Rawls (2006) soil water characteristic equations, Soil Sci. Soc. Am. J. 70: 1569-1578",
        "publisher": "Soil Science Society of America",
        "url": "https://doi.org/10.2136/sssaj2005.0117",
        "publication_year": "2006",
        "retrieved": RETRIEVED,
        "licence": "Equations cited",
        "coverage": "General pedotransfer functions",
        "data_type": "scientific_reference",
    },
    "ESA_WORLDCOVER": {
        "name": "ESA WorldCover 10 m 2021 v200",
        "publisher": "European Space Agency",
        "url": "https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200",
        "publication_year": "2022",
        "retrieved": RETRIEVED,
        "licence": "CC-BY 4.0",
        "coverage": "Global, 10 m; used to place sample plots on cropland",
        "data_type": "remotely_sensed",
    },
    "SENTINEL2_AGRISENSE": {
        "name": "Copernicus Sentinel-2 L2A (COPERNICUS/S2_SR_HARMONIZED) with Cloud Score+ and SCL masks, processed by the AgriSense pipeline",
        "publisher": "European Union / ESA Copernicus; processing: AgriSense (this project)",
        "url": "https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED",
        "publication_year": "images 2023-2026",
        "retrieved": RETRIEVED,
        "licence": "Copernicus free, full and open data policy (contains modified Copernicus Sentinel data 2023-2026); Cloud Score+ CC-BY 4.0",
        "coverage": "330 random 70 m cropland plots, 15 per district polygon",
        "data_type": "remotely_sensed",
    },
    "GEOBOUNDARIES": {
        "name": "geoBoundaries gbOpen IND ADM2 (boundary year 2021)",
        "publisher": "William & Mary geoLab",
        "url": "https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2_simplified.geojson",
        "publication_year": "2021",
        "retrieved": "2026-11-15",
        "licence": "ODbL 1.0",
        "coverage": "22 Punjab district polygons (predates Malerkotla)",
        "data_type": "official_statistics",
    },
    "AGRISENSE_APP": {
        "name": "AgriSense application database (farmer-entered field details)",
        "publisher": "AgriSense (this project)",
        "url": "",
        "publication_year": "2026",
        "retrieved": RETRIEVED,
        "licence": "Private application data; coordinates rounded to 0.01 degree",
        "coverage": "Fields saved in the app",
        "data_type": "farmer_reported",
    },
}


def source(key: str) -> Dict[str, Any]:
    return SOURCES[key]


def write_registry(csv_files: List[str]) -> pathlib.Path:
    """Write source_registry.json with, for every source, the CSV files that cite it."""
    base = datasets_dir()
    used: Dict[str, set] = {k: set() for k in SOURCES}
    for name in csv_files:
        path = base / name
        if not path.exists():
            continue
        cited = {row.get("source_name") or row.get("data_provider") or "" for row in read_csv(path)}
        for key, info in SOURCES.items():
            if any(info["name"] in c or c in info["name"] for c in cited if c):
                used[key].add(name)
    out = {
        "generated": RETRIEVED,
        "note": "Every CSV row names its source in source_name (or data_provider) and source_url. Values are cited, not re-published documents.",
        "sources": [{"id": key, **info, "associated_csv_files": sorted(used[key])} for key, info in SOURCES.items()],
    }
    target = base / "source_registry.json"
    target.write_text(json.dumps(out, indent=2), encoding="utf-8")
    (base / "sources").mkdir(exist_ok=True)
    (base / "sources" / "source_registry.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return target
