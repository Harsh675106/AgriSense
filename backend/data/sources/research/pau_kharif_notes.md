# PAU kharif variety calendar: sources and caveats

Companion to `pau_kharif_variety_calendar.csv` (157 rows, 25 columns, UTF-8).
Retrieval date for every URL below: **2026-12-17**.

## Sources used

| Use | URL | Edition / date | Notes |
|---|---|---|---|
| Main source (152 rows) | https://www.pau.edu/content/ccil/pf/pp_kharif.pdf | *Package of Practices for Crops of Punjab, Kharif 2026*, Vol. 43 No. 1, March 2026 (PDF metadata: created 24 Apr 2026, 208 pages) | Read in full for the crop chapters; text extracted with `pdftotext -layout`; tables checked against page images (PDF pp. 12, 54, 98, 105). |
| Summer moong and summer mash (5 rows) | https://www.pau.edu/content/ccil/pf/pp_rabi.pdf | *Package of Practices for Crops of Punjab, Rabi 2025-26*, Vol. 42 No. 2, August 2025 (184 pages) | The Kharif 2026 PoP has no summer moong/mash variety list. These rows say so in `notes`. |
| Paddy transplanting dates, 2024 | https://www.tribuneindia.com/news/punjab/nod-to-transplantation-of-paddy-from-june-11-620312 | The Tribune, 12 May 2024 | Says a notification was issued by the Department of Agriculture and Farmers Welfare on 11 May 2024. Transplanting allowed from **11 June** in Muktsar, Bathinda, Fazilka, Faridkot, Mansa and Ferozepur; DSR from 15 May. |
| Paddy transplanting dates, 2024 | https://www.tribuneindia.com/news/punjab/paddy-sowing-to-start-tomorrow-over-32-l-hecatres-to-be-covered-629401 | The Tribune, 10 June 2024 | Water and power supply from **15 June** in the 16 tubewell-irrigated districts. Another search snippet said the remaining 17 districts would start on 20 June. The 2024 date for the remaining districts is therefore **unconfirmed**. |
| Paddy transplanting dates, 2025 (notified) | https://www.tribuneindia.com/news/punjab/briefs-govt-notifies-date-for-paddy-transplantation-in-state | The Tribune, 24 April 2025 | Notification issued: **1 June** Ferozepur, Muktsar, Fazilka, Bathinda, Faridkot; **5 June** Gurdaspur, Pathankot, Amritsar, Tarn Taran, Ropar, Mohali, Fatehgarh Sahib, Hoshiarpur; **9 June** the other districts. DSR 15-30 May. No notification number is given. |
| Paddy transplanting dates, 2026 (announced) | https://babushahi.com/full-news.php?id=220401 | Babushahi, 29 April 2026 | Chief Minister's announced schedule, not a Gazette text: DSR 15-31 May statewide. **1 June** Gurdaspur, Pathankot, Amritsar, Tarn Taran, Rupnagar, SAS Nagar, Fatehgarh Sahib, Hoshiarpur. **5 June** Faridkot, Bathinda, Ferozepur, Sri Muktsar Sahib, Fazilka. **9 June** Ludhiana, Malerkotla, Mansa, Moga, Patiala, Sangrur, Barnala, Kapurthala, Jalandhar, SBS Nagar. The first two zones swap order compared with 2025. |
| Paddy transplanting dates, 2026 (as applied) | https://www.tribuneindia.com/news/punjab/second-phase-of-paddy-sowing-begins-today/ | The Tribune, 5 June 2026 | Confirms the 2026 phases: 1 June, 5 June and 9 June, with the district groups above. It cites the "state government's staggered paddy sowing schedule"; no notification number. A 17 June 2026 snippet mentioned a "revised transplantation schedule" causing confusion in Amritsar; what changed was not found. |

The CSV records PAU's agronomic window: nursery 20 May-20 June and transplanting 20 June-10 July, with PR 126 not later than 15 July. The government-notified start dates above are the legal earliest dates, and they are earlier than PAU's window. They are not in the CSV.
The legal basis named in search results is the Punjab Preservation of Subsoil Water Act, 2009. Its text could not be opened (see failed URLs), so its default dates are not recorded here.

## URLs that failed

- `https://www.pau.edu/content/ccil/pf/pp_kharif.pdf` and `pp_rabi.pdf` via WebFetch: the PDFs were saved but the fetch tool could not read the compressed text. They were read locally instead.
- `https://www.indiacode.nic.in/bitstream/123456789/22034/1/act_no.6_of_2009converted_acts_.pdf` (Punjab Preservation of Subsoil Water Act, 2009): redirected (301) to the indiacode.gov.in home page.
- `https://faolex.fao.org/docs/pdf/ind92054.pdf` (FAOLEX copy of the Act): HTTP 403.
- No official Punjab Gazette or agri.punjab.gov.in notification text was found for 2024, 2025 or 2026.

## Crops and items not found or only partly covered

- **Paddy hybrids**: none are recommended in the Kharif 2026 PoP. The rice chapter lists only the PR varieties and HKR 47. "Do not grow" is printed for Pusa 44, Peeli Pusa and Dogar Pusa.
- **Summer moong / summer mash**: not in the Kharif 2026 PoP except as intercrops in spring sugarcane (summer moong 20 Mar-10 Apr, summer mash 15 Mar-7 Apr, varieties not named; PDF p.89). Varieties come from the Rabi 2025-26 PoP.
- **Bt cotton hybrids**: the PoP gives no per-hybrid maturity or window. They are one group row in the CSV, and the names are listed below.
- **Maturity not printed**: PAU Bt 3, PBD 88, LD 1019, LD 949, Guara 80 ("late maturing" only), the three private Zone II maize hybrids, bajra fodder varieties, and all sugarcane varieties (maturity group and crushing months only). DSR/DSBR maturity is not printed separately; the maturity on DSBR rows is the transplanted-crop figure.
- **crop_scientific_name**: left blank on every row because the PoP does not print botanical names for these crops. Fill it from a taxonomic source with its own citation.
- **Dates not printed**: rainfed mash ("with the onset of the monsoon") is only mentioned in notes. Rainfed guar has no start or end date. Low-rainfall bajra and early sorghum fodder have a start date only. Late transplanting of PR 126 has an end date only.
- **Not extracted (outside the requested list)**: spring maize (Rabi PoP), Napier-bajra hybrid, guinea grass, cowpea fodder, dhaincha, sunnhemp, mentha.
- **Soybean**: present (SL 958, SL 744, SL 525).

## Conventions and caveats

- **Page numbers**: `source_page` gives the PDF page and the printed page. In both PoPs, PDF page = printed page + 8.
- **Converting phrases to MM-DD**: "first fortnight" = 01-15; "second fortnight" = 16 to month end; "last week of May" = 05-25 to 05-31; "last week of June" = 06-24 to 06-30; "first week of <month>" = 01-07; "mid-<month>" = 15th; "end of <month>" = last day; "end April" = 04-30 (approximate); "second fortnight of February" ends 02-28. Each converted row says so in `notes`.
- **Crop-level windows**: where the PoP gives one window for the whole crop, it is repeated on each variety row and `notes` says "crop-level". Rice nursery windows and basmati nursery/transplanting windows are variety-specific. Rice transplanting (20 June-10 July) is crop-level.
- **Maturity reference**: rice and basmati are "days after transplanting", as printed. For direct-sown crops the PoP says only "matures in N days", so `maturity_days_reference` says the counting point is not stated. For fodder, the maturity columns hold the printed harvest timing (e.g. sorghum 65-80 days after sowing), and the reference column says so.
- **Inconsistencies inside the PoP**: PMH 2 is about 83 days in the irrigated list and about 82 days in the rainfed list; both are kept on separate rows. PCB 166 is 124 days to maturity in the grain chapter and 50% flowering after 89 days in the fodder chapter. DSR is "1-15 June" in the DSR section and "from 1 June onwards" in the rice hints; the CSV uses 1-15 June.
- **Region scope**: the PoP rarely restricts a variety to a region. Restrictions recorded: PR 131 not in sub-mountainous areas; JC 12 kandi areas; JC 4 irrigated and kandi areas; mash sowing windows for the sub-montaneous region vs other areas; Mash 1137 sub-montaneous zone; Guara 80 rainfed throughout the state; CoJ 88 for saline water in south-western districts; bajra windows for low-rainfall vs other areas. The cotton chapter does not name a cotton belt, so cotton rows say "state-wide".
- **Edition drift**: the pau.edu URLs are not versioned. A search-engine summary described `pp_kharif.pdf` as "Volume 42, March 2025", but the file downloaded on 2026-12-17 is Kharif 2026, Volume 43. Values can change at the next edition (Kharif 2027 is expected around March 2027). Keep an archived copy if exact reproduction matters.
- **Not PAU recommendations**: ADV 764, CP 858 and P 3302 maize are listed as hybrids "released for Zone II at National Level". Annexure III Table B Bt hybrids are North-Zone notifications. Table B is not in the CSV.

## Bt cotton hybrids recommended for Kharif 2026 (Annexure III Table A, PDF p.179 / printed p.171)

ABCH 181, ACH 133-2, ACH 177-2, ACH 33-2, ACH 777-2, ANKUR 3224, ANKUR 3228, ANKUR 3244, ANKUR 5642, ANKUR 999,
ANKUR JASSI, Bio 841-2, Bio 846-2, GBCH 85, KCH 172, KCH 999, KDCH 441, KDCH 641, KDCHH 541, KSCH 207, KSCH 211,
MRC 7041, MRC 7301, MRC 7361, MRC 7365, NCS 4455, NCS 9002, NCS 9024, NCS 950, PCH 225, PCH 5678, PCH 876, PCH 877,
PCH 878, PCH 9602, PCH 9611, PRCH 333, PRCH 7799, RCH 314, RCH 650, RCH 653, RCH 773, RCH 776, SHAKTI 9, SOLAR 77,
SP 7114, SUPER 544, SUPER 721, SUPER 965, SUPER 971, SWCH 4735, SWCH 4744, SWCH 4750, SWCH 4755, SWCH 4768,
VICH 308, VICH 309, VICH 310 (all BG II; 58 hybrids).

## Row counts by crop

| Crop | Rows |
|---|---|
| Rice (paddy, non-basmati): 13 varieties x nursery + transplanting, PR 126 late transplanting, DSR | 28 |
| Basmati rice: 7 varieties x nursery + transplanting, 4 DSBR | 18 |
| Maize (grain): 14 PAU varieties/hybrids, 3 private Zone II hybrids, 2 rainfed | 19 |
| Maize (baby corn) | 2 |
| Bajra (grain): 5 varieties x 2 windows | 10 |
| Cotton (American): 4 varieties + 1 Bt-hybrid group row | 5 |
| Cotton (desi) | 4 |
| Moong (kharif) / Summer moong | 3 / 3 |
| Mash (kharif, 3 varieties x 2 regional windows) / Summer mash | 6 / 2 |
| Arhar | 3 |
| Soybean | 3 |
| Groundnut (spring, kharif irrigated, kharif rainfed) | 8 |
| Sesame | 2 |
| Guara grain / Guara fodder | 5 / 1 |
| Sorghum fodder (single-cut x 2 windows, multi-cut) | 6 |
| Maize fodder (3 varieties x 2 windows) | 6 |
| Bajra fodder | 4 |
| Sugarcane (12 spring-planting rows: 7 early + 5 mid-late; 7 autumn-planting rows) | 19 |
| **Total** | **157** |
