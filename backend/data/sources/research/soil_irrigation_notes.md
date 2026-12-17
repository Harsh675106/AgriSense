# Soil and irrigation reference data for Punjab: sources and caveats

Retrieval date for every URL below: **2026-12-17**.
Files:
- `pau_irrigation_schedules.csv`: 93 rows (Part A).
- `punjab_district_soil_reference.csv`: 128 rows (Part B).

Every value was read from a fetched page or PDF. PDFs were text-extracted (`pdftotext -layout`), and ambiguous tables were checked against the rendered page image. Cells are blank where the source gives no value.

## Part A: PAU irrigation schedules

### Sources used
| Source | URL | Notes |
|---|---|---|
| PAU Package of Practices for Crops of Punjab, **Rabi 2025-26** (Vol. 42 No. 2, Aug 2025) | https://www.pau.edu/content/ccil/pf/pp_rabi.pdf | 184 PDF pages; printed page = PDF page - 8 |
| PAU Package of Practices for Crops of Punjab, **Kharif 2026** (Vol. 43 No. 1, Mar 2026) | https://www.pau.edu/content/ccil/pf/pp_kharif.pdf | Newer than the requested Kharif 2025; printed page = PDF page - 8 |
| PAU Package of Practices for Cultivation of **Vegetables 2021** (Jul 2021) | https://www.pau.edu/content/ccil/pf/pp_veg.pdf | Used for potato only. It is the edition hosted at this URL; no newer one was found |

`source_page` gives the printed page with the PDF page in brackets.

### Conventions in the CSV
- `irrigation_number`: `0` = pre-sowing irrigation (rauni), `1`, `2` ... = ordinal irrigation, `total N-M` = season total stated by PAU.
- `days_after_sowing_*` is filled only when the source gives days or weeks after sowing (weeks x 7, e.g. "three weeks" = 21; noted in `notes`). It is left blank when:
  - the timing counts from **transplanting or planting** (paddy ponding, sugarcane, potato), which is stated in `growth_stage_or_timing`/`notes`;
  - the source gives an **interval after the previous irrigation** (the wheat 2nd-4th irrigation table);
  - the wording is vague (sunflower "about a month").
- `depth_mm` is filled only where PAU gives a depth: wheat rauni 10 cm, wheat table irrigations 7.5 cm, raya/gobhi sarson rauni 10-12 cm. The 75 mm in the gypsum row is the reference depth used in that rule, not a crop schedule. The paddy 10 cm figure is a *maximum ponding depth* and is kept out of `depth_mm`.
- Drip rows give minutes per irrigation at the stated dripper discharge (PAU's adjustment: time x 2.2 / actual discharge).
- `evidence_quote` is verbatim, under 20 words, and keeps PAU's typos ("irrgation", "irrigaton", "begining"). A script matched every quote against the extracted text. Seven quotes span a line or page break or a two-column layout and were checked by eye.

### What was found
- **Wheat**: rauni 10 cm (not after rice). First irrigation light, 3 weeks (October sowing) or 4 weeks (later sowing) after sowing. Table of 2nd/3rd/4th irrigations of 7.5 cm by sowing window. Light soils: advance the first irrigation; heavy paddy soils: one week later. Rain rule (+5 days per cm to end-January, +2 days after). Last irrigation end-March, or 10 April for sowing after 5 December. 8 vs 16 kiaras per acre on heavy vs light soils. Happy/Smart Seeder fields: 25-30 DAS on light soils, 30-35 DAS on medium-heavy soils. PBW 1 Chapati: one irrigation fewer in medium soils. Sub-surface drip.
- **Paddy**: bed nursery; 2 weeks continuous ponding after transplanting, then irrigate 2 days after ponded water infiltrates. **Tensiometer rule**: 15-20 cm depth, 150 +/- 20 cm soil matric tension or the yellow strip. Maximum 10 cm standing water; stop about a fortnight before maturity. Ridge/bed transplanting on heavy soils; basmati; DSR (tar-wattar first irrigation ~21 DAS; dry-seeded at 0 and 4-5 DAS; 5-7 day intervals by soil type; stop 10 days before harvest). Cut-off irrigation before wheat.
  - The PoP never uses the words "alternate wetting and drying". Its intermittent rule ("two days after the ponded water has infiltrated") is the closest equivalent.
- **Maize** (kharif 4-6 irrigations; spring maize 25-30 DAS, then 2-weekly to 10 April and weekly after). **Cotton** (4-6; first at 4-6 weeks, earlier on light soils or ridges; last by end-September; poor-water alternate furrows; drip). **Sugarcane** (7-12 days in April-June, monthly in November-January, frost irrigations, autumn cane, sub-surface drip). **Raya / gobhi sarson / toria**. **Gram** (one irrigation, never before 4 weeks; none after rice on heavy soils). **Potato** (7-8 irrigations, first right after planting, drip, seed crop). **Sunflower** (6-9). **Summer moong** (3-5; first at 25 DAS; stop at 55 DAS). **Berseem** (first at 3-5 days on light soils, 6-8 days on heavy soils).
- General PAU rules: kiara numbers and slopes by soil type and pump discharge; poor-quality water on light soils; gypsum for RSC > 2.5 me/l.

### Not found
- **IW/CPE ratio**: neither PoP contains an IW/CPE (or CPE) scheduling statement; searching the extracted text for "CPE" found nothing. Web searches turned up PAU field-trial papers on wheat IW/CPE 0.6-1.0, but those are research results, not PAU recommendations. They were not fetched or used.
- **Tensiometers**: mentioned for paddy only.
- **Depth per irrigation**: not given for most crops (only wheat, the raya rauni, and the gypsum rule).
- The Rabi 2025-26 PoP gives no wheat irrigation days after sowing for the 2nd-4th irrigations. It gives only weeks after the previous irrigation, plus "about 50-55 days after sowing" for the 2nd irrigation in the nitrogen section.

## Part B: district soil reference

### Sources used
| Source | URL | Used for |
|---|---|---|
| ICAR-CRIDA District Agriculture Contingency Plans (prepared by PAU), section 1.4 "Major Soils", p. 2 | Amritsar: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%201-Amritsar%2030.04.2011.pdf | soil-type share / area |
| | Bathinda: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%202-Bathinda%2030.04.2011.pdf | |
| | Faridkot: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%203-Faridkot%2030.04.2011.pdf | |
| | Hoshiarpur: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%204-Hoshiarpur%2030.04.2011.pdf | |
| | Ludhiana: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%205-Ludhiana%2030.04.2011.pdf | |
| | Barnala: https://www.icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%206-Barnala%2030.04.2011.pdf | |
| | Gurdaspur: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%207-Gurdaspur%2030.04.2011.pdf | |
| | Moga: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%208-Moga%2030.04.2011.pdf | |
| | Jalandhar: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%209-Jalandhar%2030.04.2011.pdf | |
| | Mansa: https://www.icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%2010-Mansa%2030.04.2011.pdf | |
| | Patiala: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%2011-Patiala%2030.04.2011.pdf | |
| | Ropar: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%2012-Ropar%2030.04.2011.pdf | |
| | Sangrur: https://www.icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%2013-Sangrur%2030.04.2011.pdf | |
| | Sri Muktsar Sahib: https://icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/PUNJAB%2018-%20Sri%20Muktsar%20Sahib%2031.05.2011.pdf | |
| | Pathankot (2016): https://icar-crida.res.in/CP/Punjab/PUNJAB%2020-Pathankot-07.05.2016.pdf | |
| | Fazilka (2016): https://www.icar-crida.res.in/CP/Punjab/PUNJAB%2022-Fazilka-07.05.2016.pdf | |
| PAU PoP Rabi 2025-26, ch. 7 (pp. 106-108) and Kharif 2026, ch. 11-12 (pp. 151-157) | URLs as in Part A | soil-test class limits; districts that generally show K deficiency; 42% of the state area with high-salt tubewell water |
| Environment Statistics of Punjab 2011, Economic & Statistical Organisation Punjab (pp. 41-43, 89) | https://pbeso.punjab.gov.in/esostatic/Static/PDF/Publications/Envoirnment-Statistical/Environment-Statistics-Punjab-2011.pdf | qualitative texture by district (loamy / clayey / sandy); state shares low in N and P; Kandi belt K |
| Setia, Verma & Sharma 2012, J. Geographic Information System 4(1), doi:10.4236/jgis.2012.41010 (Moga; 267 samples, April 2005) | https://file.scirp.org/Html/10-8401021_17075.htm | P and K classes as % of district area; OC range and mean; profile pH |
| Verma & Patel 2005, Int. J. Agric. Biol. 7(2):295-297 (Mansa; 208 samples) | https://agris.fao.org/search/en/records/6472434c53aa8c896303e6e3 | OC, P, K ranges and means; 3% of samples low in K (abstract only) |

### Coverage
- **Soil type shares (contingency plans), 16 districts**: Amritsar, Bathinda, Faridkot, Hoshiarpur, Ludhiana, Barnala, Gurdaspur, Moga, Jalandhar, Mansa, Patiala, Rupnagar, Sangrur, Sri Muktsar Sahib, Pathankot, Fazilka.
- **No contingency plan obtained**: Ferozepur, Fatehgarh Sahib, Kapurthala, SBS Nagar, SAS Nagar, Tarn Taran, Malerkotla.
- **District fertility statistics**: only Moga and Mansa (single peer-reviewed studies, 2005 data).
- **Not found for any district from an official source**: the share of samples low/medium/high in OC, P and K, and pH/EC class shares.

### Failed or blocked
- **Soil Health Card portal** (https://soilhealth.dac.gov.in/): HTTP 503. It is a JavaScript dashboard, so district drill-downs could not be read.
- **IndiaStat** "Status of Macro Nutrients of Soil (Cycle-II) in Punjab" (https://www.indiastat.com/table/template/Punjab-state/agriculture/state-wise-status-macro-nutrients-soil-cycle-ii-in/1345832): blocked by a CAPTCHA, which was not attempted.
- **Parliament answers** with state-wise Soil Health Card class counts:
  - eparlib.sansad.in (https://eparlib.sansad.in/bitstream/123456789/2989191/1/AS34_TvCLSp.pdf): connection timed out.
  - rsdebate.nic.in (https://rsdebate.nic.in/bitstream/123456789/731846/1/PQ_257_05082022_U2256_p147_p153.pdf): redirected to a generic page.
- **DNS failures** (host not found):
  - kvk.icar.gov.in contingency plans for Amritsar, Kapurthala, Tarn Taran and SBS Nagar (e.g. https://kvk.icar.gov.in/Contigencyplan/Kapurthala%20626656a4-535c-46fd-8c8d-8677c73a6bb7.pdf);
  - krishi.icar.gov.in (https://krishi.icar.gov.in/jspui/handle/123456789/49508);
  - Punjab Dept. of Soil & Water Conservation "Punjab Soils" (https://dswcpunjab.gov.in/contents/punjab_soils.html).
- **Guessed CRIDA URLs returned 404**: Tarn Taran ("PUNJAB 19- Tarn Tarn 31.05.2011.pdf"), Ferozepur and Kapurthala. The CRIDA directory listing (https://www.icar-crida.res.in/CP/Punjab/PAU,%20Ludhiana/) returned 403.
- **Benbi & Brar 2009**, Agron. Sustain. Dev. 29:257-265 (25-year Punjab soil-test record; may hold district data):
  - https://www.agronomy-journal.org/10.1051/agro/2008070 returned 403;
  - https://scispace.com/pdf/a-25-year-record-of-carbon-sequestration-and-soil-properties-2r3avfw34g.pdf returned an empty page.
  - Not used.
- **Other blocked pages**: ResearchGate (Punjab fertility mapping paper, table "Organic carbon content (OC %) in soils of Punjab", https://www.researchgate.net/figure/Organic-carbon-content-OC-in-soils-of-Punjab_tbl4_305459896), core.ac.uk PDFs and journalijpss.com all returned 403.
- **Empty or moved pages**:
  - DECC Punjab "Soils of Punjab" PDF (https://decc.punjab.gov.in/wp-content/uploads/2019/07/Soils-of-Punjab.pdf) now opens the home page.
  - AMiner abstract page did not load.
  - The PAU publications list (https://pau.edu/content/ccil/pf/pau_pub_2026.pdf) returned 404.

### Leads read but deliberately not used
- **Chambal Fertilisers, "Soil Fertility Status of North-Western States of India" (2012)**, https://www.chambalfertilisers.com/pdf/annual/SoilFertilityBookApr1812OPf.pdf.
  - It lists Punjab districts as low/medium/high for OC, P and K, and gives state shares of samples, from the company's own labs (1995-2011).
  - Excluded because it is neither official nor peer-reviewed, and its district table extracts with jumbled columns.
- **Down To Earth, 8 Oct 2024** (https://www.downtoearth.org.in/agriculture/punjab-dead-soil-in-indias-food-bowl-is-about-to-summon-the-ghost-of-infertility): a news article with state-level SOC remarks and no district class data.
- **The Tribune, 2 Jun 2019** (https://www.tribuneindia.com/news/archive/punjab/govt-prepares-soil-fertility-map-finds-grave-deficiencies-781946): state counts of fields deficient in micronutrients only.
- **PIB, "Saving Soil, Securing Farms", 24 Jul 2026** (https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/jul/doc2026724930801.pdf): national figures only.
- **IJPSS 2024 review manuscript** (https://sdiopr.s3.ap-south-1.amazonaws.com/2024/Sep/17-Sep-24-2ed%20Time/2024_IJPSS_121395/Rev_IJPSS_121395_Yay_A.pdf): an under-review draft with reviewer comments, citing others' work. Not used.
- **Punjab Department of Agriculture page** (https://agri.punjab.gov.in/?q=node/62): no soil statistics.

### Caveats
- The contingency-plan tables are short and sometimes inconsistent:
  - Moga's percentages sum to 57.8.
  - Bathinda's area column (sum 3.34 "'000 ha") cannot be right for a 337 '000 ha district.
  - Sri Muktsar Sahib gives only one class, equal to its net sown area.
  - Mansa's classes are landforms, not textures.
  - Pathankot (2016) repeats the 2011 Gurdaspur figures and coordinates exactly.
  - Fazilka (2016) prints a 585 '000 ha geographical area that should be checked.
- Values are recorded as printed, with these issues noted per row. The plan template names NBSS&LUP soil resource maps as the soil data source. The plans describe soil families ("coarse loamy", "fine loamy"), not field-level texture.
- PAU class limits are in **kg per acre** (P as elemental P; K as K2O), not kg/ha.
- The Moga P and K shares are **% of district area** from a kriged map, not % of samples. The Moga P classes sum to 96.8% as printed.
- The Mansa values come from the AGRIS abstract; the full text was not available. Neither study gives a sampling period beyond "April 2005" (Moga).
- Environment Statistics 2011 is descriptive (no sample basis) and uses 2011 district names and boundaries.
- Soil data are 2005-2016 vintage. Newer Soil Health Card results exist but could not be retrieved without the JavaScript portal.
