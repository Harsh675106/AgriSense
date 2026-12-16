# Punjab crop structure data (official statistics)

Retrieved 15 Nov 2026. These are the only crop statistics used by crop analysis
(`app/services/crop/crop_type.py`): a crop cycle's probability is the district's crop share for the
cycle's season (the prior) times the satellite evidence from the field, normalised (Bayes' rule).
The synthetic `punjab_gee_5000_advanced_records.csv` that came before them was deleted in Dec 2026.

| File | What it is |
|---|---|
| `punjab_crop_area_2014_2025.csv` | Tidy table: district × season × crop × agricultural year, 2014-15 to 2024-25 |
| `punjab_crop_priors.json` | Derived crop shares per district and season (P(crop \| district, season)), 10-year trends |
| `punjab_districts.geojson` | 22 Punjab district polygons, used to find a field's district |
| `sources/punjab_apy/des/*.html`, `sources/punjab_apy/upag/*.json` | Raw snapshots exactly as downloaded |

To rebuild, run these from `backend/` (they need internet only for the fetch steps):
```bash
python scripts/punjab_crop_stats/fetch_des_apy.py data/sources/punjab_apy/des 2013 2022
python scripts/punjab_crop_stats/fetch_upag_apy.py data/sources/punjab_apy/upag 2022,2023,2024
python scripts/punjab_crop_stats/build_punjab_crop_dataset.py
python scripts/punjab_crop_stats/build_punjab_districts_geojson.py
```

## Sources

Every number in the CSV comes from one of these two official sources. Nothing is interpolated or estimated.
The `source` column names the source on each row.

1. **DES Area-Production-Yield (APY) report**, Directorate of Economics & Statistics,
   Ministry of Agriculture & Farmers Welfare: https://data.desagri.gov.in/website/crops-apy-report-web
   - Used for **2014-15 to 2022-23**. The portal had no district data after 2022-23.
   - Query: state Punjab, all districts, one crop per request, all seasons.
2. **UPAg "Complete APY Dataset (District Level)"**, Unified Portal for Agricultural Statistics, DA&FW:
   https://www.upag.gov.in/dash-reports/desdistrictwisecompletedatasetreport
   - Used for **2023-24 and 2024-25**. Every row is marked "Final Estimate".
   - Units were set to "Actual" (ha, tonnes, kg/ha).
   - Covers three categories: Food Grains, Oilseeds and Commercial Crops.
   - Cross-check for 2022-23, where both sources have data: UPAg matches DES except a few small revisions.
     For example, Ludhiana rice is 258,800 ha in both and Bathinda cotton is 70,500 ha in both,
     but Jalandhar maize is 4,300 ha in DES and 4,500 ha in UPAg.

District boundaries come from **geoBoundaries gbOpen IND ADM2** (boundary year 2021, source Pathways Data / lgdirectory.gov.in,
licence ODbL 1.0), simplified release `9469f09`:
https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2_simplified.geojson

## CSV columns

| Column | Meaning |
|---|---|
| `year` | Agricultural year, e.g. `2023-24` (July–June) |
| `season` | `Kharif`, `Rabi`, `Summer`, or `Whole Year`. Sugarcane is always `Whole Year`: DES publishes it that way and UPAg lists it as Kharif. |
| `district` | Canonical district name: Ferozepur, Sri Muktsar Sahib, Shahid Bhagat Singh Nagar (Nawanshahr), Sahibzada Ajit Singh Nagar (Mohali), … |
| `crop` | Canonical crop name |
| `area_hectares` | Area, ha |
| `production_tonnes` | Production in tonnes. **Rice is in rice (milled) terms, not paddy** (the DES convention). **Cotton is lint**, converted from bales of 170 kg. |
| `yield_kg_per_ha` | DES yield converted from t/ha (cotton: bales/ha × 170). UPAg yield is used as published. |
| `source` | Source name and URL |
| `district_as_published`, `crop_as_published`, `season_as_published` | Original spelling, kept for traceability |

## Coverage

- **Districts:** 23 in all.
  - The 22 districts that existed through 2020-21 have data for all 11 years.
  - **Malerkotla** has its own rows only from 2021-22, when it was carved out of Sangrur.
- **Years:** 2014-15 to 2024-25 (11 years), 2,150 rows (1,725 from DES, 425 from UPAg).
- **Crops with all 11 years:**
  - Major crops: Rice, Wheat, Maize, Cotton (lint), Sugarcane, Rapeseed & Mustard.
  - Pulses: Moong, Tur (Arhar), Gram, Urad, Lentil (Masoor).
  - Other crops: Barley, Guar Seed, Sesamum, Groundnut.
- **Crops with partial years:**
  - Bajra and Sunflower: 2016-17 onward.
  - Peas & Beans: 2014-15 to 2021-22, DES only.
  - Other Oilseeds: 2019-20 to 2022-23, DES only.
  - Other Pulses: 2023-24 onward, UPAg only.
  - Small Millets: 2022-23 only.
  - A missing district-year means the source published no area for that crop there.

State totals match published Punjab figures:
- Rice: 28.9 lakh ha (2014-15), rising to 32.4 lakh ha (2024-25).
- Wheat: about 35 lakh ha every year.
- Cotton: 4.2 lakh ha (2014-15), falling to 1.6 lakh ha (2024-25).

The 2024-25 cotton figure is the DES Final Estimate. The state Agriculture Department's own sowing reports can differ from it.

## Gaps (not in DES/UPAg district APY)

- **Potato, onion, other vegetables, kinnow and other fruits.** These are horticulture crops, reported by NHB and the
  Punjab Horticulture Department, not in district APY. The only district potato table found was a single year
  (2023-24) on a PAU page, so it was not added.
- **Fodder crops** (berseem, fodder maize/sorghum). They cover several lakh ha in Punjab, but district APY does not report them.
- **Basmati vs non-basmati rice.** APY reports total rice only.
- **Summer moong** appears as `Summer` only in UPAg (2023-24 onward). DES lists some moong under Rabi.
  The two series are therefore not directly comparable.
- No district data before 2014-15 was included. DES has it back to 1997-98 if needed.

## How the priors are derived (`punjab_crop_priors.json`)

- Crops are mapped to the labels crop fusion uses:
  - Rice → Paddy
  - Wheat → Wheat
  - Cotton (lint) → Cotton
  - Maize → Maize
  - Sugarcane → Sugarcane
  - every other crop → Other Crop
- Each label's share is computed per district, season and year, over the latest 10 years (2015-16 to 2024-25):
  - **Kharif** = Kharif crops + sugarcane.
  - **Rabi** = Rabi crops + sugarcane.
  - Summer crops are left out of both, so the series stays comparable across the two sources.
- Malerkotla is merged into Sangrur. The district polygons predate Malerkotla, and this keeps the 10-year series on one boundary.
- Fields stored per label:
  - `share_10yr_mean`
  - `share_recent_3yr`: the mean for 2022-23 to 2024-25. **Crop analysis uses this one as the prior.**
  - `trend_pp_per_year`: OLS slope in percentage points per year.
  - `share_by_year`
- A `Punjab` entry holds state-level shares, for reference only. A field within about 5 km of a district polygon uses
  that district; a field farther away is outside Punjab, and the app refuses it instead of using state shares.
- **Caveat:** shares are of APY-reported area only. Because of the gaps above, `Other Crop` is understated.
