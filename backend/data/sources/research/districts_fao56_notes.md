# Sources, failures and caveats: Punjab districts and FAO-56 crop tables

All pages were retrieved on **2026-12-17**. No value in either CSV was filled from memory. A cell is blank when no fetched page stated the value.

Files:
- `punjab_districts_reference.csv`: 23 rows, one per district.
- `fao56_crop_tables.csv`: 140 rows (Table 12: 39, Table 22: 30, Table 11: 71).

---

## Part A: Punjab districts

### Sources used

**LGD district codes and current official names (Local Government Directory, via the Government of India open-data portal)**
- https://www.data.gov.in/resource/local-government-directory-lgd-districts : dataset "Local Government Directory (LGD) - Districts", published by the Ministry of Panchayati Raj. Its reference URL is lgdirectory.gov.in, and it is updated monthly.
- https://api.data.gov.in/resource/37231365-78ba-44d5-ac22-3deec40b9197?format=json&limit=100&filters[state_code]=3 : the same dataset's API. The call used the public sample `api-key` that the resource page shows to every visitor; the key is left out of this file. The API returned `updated_date` 2026-12-17T03:00:29Z and `total` 23 records for state code 3 (Punjab). The fields used were `district_code` (the LGD code), `district_name_english` and `district_census2011_code`.

**Census 2011 district codes**
- https://censusindia.gov.in/nada/index.php/catalog/6875 : Census 2011 table PC11_A03a-03 (A-03 Appendix, Punjab). It lists the location code of each district and sub-district: 035 Gurdaspur through 054 Barnala. It also shows that Pathankot and Dhar Kalan were sub-districts of Gurdaspur, Fazilka, Jalalabad and Abohar were sub-districts of Firozpur, and Malerkotla was a sub-district of Sangrur.
- https://censusindia.gov.in/nada/index.php/catalog/17806 : the Census 2001 Punjab list (17 districts with 2-digit codes). It was used only to confirm that those codes are a different scheme. None of its codes are in the CSV.
- https://censusindia.gov.in/nada/index.php/api/catalog/search?sk=DCHB%20Punjab%202011&ps=100 : the catalogue search used to find the District Census Handbooks (DCHB).
- The DCHB 2011 Part A PDFs, Census of India 2011, Punjab Series 04, Part XII A. Their "Brief history of the district" and "Origin of name" sections were read. URL pattern: `https://censusindia.gov.in/nada/index.php/catalog/<id>/download/<n>/DH_2011_03xx_PART_A_DCHB_<DISTRICT>.pdf`, for these catalogue ids:
  982 Amritsar, 984 Barnala, 986 Bathinda, 988 Faridkot, 990 Fatehgarh Sahib, 992 Firozpur, 994 Gurdaspur, 996 Hoshiarpur, 998 Jalandhar,
  1000 Kapurthala, 1002 Ludhiana, 1004 Mansa, 1006 Moga, 1008 Muktsar, 1010 Patiala, 1012 Rupnagar, 1014 Sahibzada Ajit Singh Nagar,
  1016 Sangrur, 1018 Shahid Bhagat Singh Nagar, 1020 Tarn Taran. The exact URLs are in each CSV row's `source_urls`.

**District formation: Punjab Government Gazette notifications (Punjab Revenue Department)**
- https://revenue.punjab.gov.in/?q=revenue_establishment : the list of notifications.
- https://revenue.punjab.gov.in/sites/default/files/N_17.7.1972.pdf : Faridkot, effective 7 Aug 1972.
- https://revenue.punjab.gov.in/sites/default/files/N_8.4.1992.pdf : Mansa, effective 13 Apr 1992.
- https://revenue.punjab.gov.in/sites/default/files/N_9.4.1992.pdf : Fatehgarh Sahib, effective 13 Apr 1992.
- https://revenue.punjab.gov.in/sites/default/files/N_5.11.1995.pdf : Muktsar, effective 7 Nov 1995.
- https://revenue.punjab.gov.in/sites/default/files/N_5.11.1995_1.pdf : Nawanshahr (now Shahid Bhagat Singh Nagar), effective 7 Nov 1995.
- https://revenue.punjab.gov.in/sites/default/files/N_23.11.1995.pdf : Moga, with immediate effect (dated 23/24 Nov 1995).
- https://revenue.punjab.gov.in/sites/default/files/RE-II_5.4.2006.pdf : Sahibzada Ajit Singh Nagar, effective 14 Apr 2006.
- https://revenue.punjab.gov.in/sites/default/files/RE-II_8.6.2006.pdf : Tarn Taran, effective 16 Jun 2006.
- https://revenue.punjab.gov.in/sites/default/files/RE_II_8.11.2006.pdf : Barnala, effective 19 Nov 2006.
- https://revenue.punjab.gov.in/sites/default/files/RE-II_27.7.2011_Pathankot.pdf : Pathankot, immediate effect, 27 Jul 2011.
- https://revenue.punjab.gov.in/sites/default/files/RE-II_27.7.2011_Fzr.pdf : Fazilka, immediate effect, 27 Jul 2011.
- https://revenue.punjab.gov.in/sites/default/files/Notification%20%28RE2_%20Malerkotla%29.pdf and https://revenue.punjab.gov.in/?q=regarding-creation-new-district-malerkotla : Malerkotla, immediate effect, 2 Jun 2021.

The Faridkot, Mansa, Muktsar, Nawanshahr, Moga and Malerkotla notifications have a text layer. The Fatehgarh Sahib, SAS Nagar, Tarn Taran, Barnala, Pathankot and Fazilka notifications are scans; they were read from rendered page images.

**District websites (NIC / S3WaaS)**
- https://amritsar.nic.in/about-district/ , https://amritsar.nic.in/history/
- https://barnala.gov.in/about-district/ , https://barnala.gov.in/about-district/history/ , https://barnala.gov.in/
- https://bathinda.nic.in/about-district/ , https://bathinda.nic.in/history/
- https://faridkot.nic.in/about-district/ , https://faridkot.nic.in/history/
- https://fatehgarhsahib.nic.in/about-district/ , https://fatehgarhsahib.nic.in/history/
- https://fazilka.nic.in/about-district/ , https://fazilka.nic.in/history/ (the history page is an empty template)
- https://ferozepur.nic.in/about-district/
- https://gurdaspur.nic.in/about-district/
- https://hoshiarpur.nic.in/about-district/ , https://hoshiarpur.nic.in/history/
- https://jalandhar.nic.in/ , https://jalandhar.nic.in/about-district/
- https://kapurthala.gov.in/about-district/ , https://kapurthala.gov.in/history/
- https://ludhiana.nic.in/about-district/
- https://malerkotla.nic.in/ , https://malerkotla.nic.in/about-district/ , https://malerkotla.nic.in/history/
- https://moga.nic.in/about-district/ , https://moga.nic.in/history/
- https://muktsar.nic.in/about-district/
- https://nawanshahr.nic.in/ , https://nawanshahr.nic.in/history/
- https://pathankot.nic.in/about-district/
- https://patiala.nic.in/about-district/ , https://patiala.nic.in/history/
- https://rupnagar.nic.in/about-district/
- https://sangrur.nic.in/about-district/ , https://sangrur.nic.in/history/
- https://sasnagar.nic.in/about-district-second/ (the redirect target of /about-district/), https://sasnagar.nic.in/history/
- https://tarntaran.nic.in/about-district/ , https://tarntaran.nic.in/history/

### Consulted but not used for any value
- https://en.wikipedia.org/wiki/List_of_districts_of_Punjab,_India : secondary. It conflicts with the official notifications in several places. It gives Barnala as 2011 (the notification says 19 Nov 2006) and Muktsar as 1992 (the notification says 7 Nov 1995). It names Hoshiarpur as Nawanshahr's only parent (the notification names Jalandhar and Hoshiarpur) and Patiala and Ropar as Fatehgarh Sahib's parents (the notification adds Ludhiana). It also says Moga came from Faridkot and Ferozpur (the notification names only Faridkot).
- https://wiki.openstreetmap.org/wiki/Districts_in_Punjab,_India : has no LGD or Census codes.
- https://surveyofindia.gov.in/UserFiles/files/Punjab(1).pdf : Survey of India Digital Data Register (2025). It has no district codes.
- https://pbeso.punjab.gov.in/esostatic/Static/PDF/Publications/Demography/MC/MCS-2019-20.pdf : has no LGD codes.
- https://ramseraph.github.io/opendata/lgd/ : a third-party LGD mirror. It was not used.

### Failures
- **lgdirectory.gov.in**: the citizen district view (`globalviewdistrictforcitizen.do`) and `downloadDirectory.do` both need a CAPTCHA. They were not used, and the CAPTCHA was not bypassed. The documented web services `https://lgdirectory.gov.in/webservices/lgdws/districtList?stateCode=3` and `.../webservice/lgdws/districtList?stateCode=3` returned HTTP 404.
- The static data.gov.in file `https://www.data.gov.in/files/ogd20/ogdpv2dms/s3fs-public/datafile/lgd_districts.csv` returned HTTP 403. WebFetch of the data.gov.in resource page also returned 403, but curl reached it.
- `https://secc.gov.in/getDisableCategoryExclusionStateLgdReport.htm/3`: DNS failure.
- `https://panchayat.gov.in/en/document-category/consolidated-local-government-directory-lgd-codes-of-panchayats/`: HTTP 404.
- `https://ckandev.indiadataportal.com/dataset/lgd-codes/resource/19df978a-675e-4ff5-8015-d0e1de447319`: HTTP 403.
- `https://indianexpress.com/article/explained/punjab-district-creation-history-anandpur-sahib-10335906/`: the fetch was blocked.
- No response from `barnala.nic.in`, `kapurthala.nic.in`, `mansa.nic.in`, `mansa.gov.in` or `sbsnagar.nic.in`. Barnala and Kapurthala were reached on their `.gov.in` domains. Mansa's website was never reached, so its row relies on the notification and the DCHB.

### Caveats
- **LGD codes**: all 23 come from the official data.gov.in LGD dataset (Ministry of Panchayati Raj, updated 2026-12-17). None were confirmed on lgdirectory.gov.in itself, because of the CAPTCHA. As a consistency check, the dataset's `district_census2011_code` matches the Census 2011 catalogue for all 20 districts that existed in 2011.
- **LGD names** are used as `district_name`. LGD writes "S.A.S Nagar" and "Ferozepur", while Census 2011 writes "Sahibzada Ajit Singh Nagar" and "Firozpur".
- **Census 2011 codes** are the 3-digit district location codes (035–054) without the state code 03. Fazilka, Pathankot and Malerkotla were created after Census 2011 (the LGD dataset shows 000 for them), so their cells are blank. Their 2011 parent sub-districts are named in `notes`.
- **`year_formed`**: an ISO date is the effective date stated in the Punjab notification, which can differ from the date the notification was issued; both are given in `notes`. A plain year is used where only a year is stated: Bathinda and Sangrur 1948 (DCHB), Ludhiana 1847 (DCHB). Rupnagar's 1966-11-01 comes from the district website and the DCHB.
- The cell is left blank for Amritsar, Ferozepur, Gurdaspur, Hoshiarpur, Jalandhar, Kapurthala and Patiala, because no fetched page states their formation date. `notes` quotes the nearest statements found: the 1846 annexation, Gurdaspur becoming the headquarters in 1852, and the PEPSU merger in 1948/1956.
- **`formed_from`** for 2006–2021 districts gives the parent district and the tehsils transferred, as in the notification. Rupnagar's parent (1966) was not stated on any fetched page.
- **Headquarters**: for Jalandhar it is inferred from "District Administrative Complex Jalandhar" on the district website, since no explicit headquarters sentence was found. For Mansa it comes from the DCHB, because the 1992 notification does not name a headquarters.
- **Alternative names** are only spellings seen on fetched pages: Bhatinda; Jullundur (1972 notification); Firozpur, Ferozpur, Ferozepore; Ropar, Roopnagar; Nawanshahr, Nawanshahar, Shaheed Bhagat Singh Nagar, SBS Nagar; Sahibzada Ajit Singh Nagar, SAS Nagar, Mohali; Muktsar; Maler Kotla; Tarn Taran Sahib.
- The district websites carry some template errors (for example, the sasnagar.nic.in home page shows another district's area and language figures). No value was taken from those widgets.

---

## Part B: FAO Irrigation and Drainage Paper 56 (Allen et al., 1998)

### Sources used
- https://www.fao.org/3/x0490e/x0490e00.htm : the table of contents, used to find the chapter pages.
- https://www.fao.org/3/x0490e/x0490e0b.htm : Chapter 6, which holds Table 11 (stage lengths) and Table 12 (single Kc and maximum crop height), with their footnotes.
- https://www.fao.org/3/x0490e/x0490e0e.htm : Chapter 8, which holds Table 22 (maximum root depth Zr and depletion fraction p), with its footnotes.
- https://www.fao.org/3/x0490e/x0490e0c.htm : Chapter 7, checked; it contains no target table.

The values were parsed from the HTML table cells and are stored as text exactly as they appear, including ranges such as `0.25-0.4`, `1.15-1.20` and `30/45`.

### Failures
- `https://www.fao.org/3/x0490e/x0490e2a.gif` (the image used as the Table 12 "Kc ini" column header) returned an HTML page instead of the image. Footnote 1 is assigned to the Kc ini column because the footnote's own text is about Kc ini.
- `https://www.fao.org/3/x0490e/x0490e.pdf` redirects (301) to openknowledge.fao.org. It was not fetched, so the printed PDF was not used to check the HTML anomalies listed below.

### Caveats
- **Footnotes**: the HTML uses footnote numbers, not letters. The `footnotes` column records each number with the column it is attached to, for example `10 (kc_end)`. Table 11's title footnote (`*`, stage lengths are indicative) is recorded on every Table 11 row. Table 22's column-header footnotes 1 (root depth) and 2 (p applies for ETc of about 5 mm/day, with the adjustment p = p_table + 0.04 (5 − ETc)) are recorded on every Table 22 row.
- **Table 12 Kc ini**: in most crop rows the Kc ini cell is blank. The table gives Kc ini once in the crop-group heading row (for example "i. Cereals" 0.3), and that value applies to the group. These group rows are included as `<group> (group row)`, and every member row whose Kc ini is blank says so in `footnotes`. "Sugar Cane" is printed as the group heading "k. Sugar Cane" with its own values.
- **Region flags** for Table 11 are stored in `footnotes` as `REGION_FLAG: ...`, because the requested columns have no flag column. The flag is set when the region text literally contains India, Pakistan or "Pakis.", Asia (no row matches), or "Arid" / "(Semi) Arid" (shown as arid/semi-arid). Rows for Philippines, Japan and China are flagged "Asian country". Desert regions without the word "arid" (e.g. "Calif. Desert, USA") are not flagged.
- **Anomalies in the HTML, kept as found**:
  - Maize (sweet), Idaho row: L_late is shown as `103`. It is probably 10 with footnote 3 attached and the superscript lost; footnote 3 says sweet maize's late season is about 35 days if the grain is left to mature. The stages add up to 100 (with 10) against a printed total of 110.
  - Rice, second row: L_dev is shown as `30.`.
  - Groundnut: the planting-date column shows "Dry" / "season" split across two rows (meaning "dry season"). The third row shows "May May/June".
  - Barley/Oats/Wheat rows 4 and 5 (Apr, Nov): the region cell is blank. Row 2's region is "35-45 °L" (latitude).
  - Winter wheat "with non-frozen soils" in Table 12: the maximum height cell is blank.
- **Coverage**: mustard is not listed in any of the three tables; "Rapeseed, Canola" is the nearest entry. Table 11 has no rows for rapeseed/canola, chickpea or clover/berseem. Table 12 and Table 22 have both "Chick pea" and "Grabanzo". "Green Gram and Cowpeas" stands in for mung bean; "Beans, dry and Pulses" (Tables 12 and 22) and "Beans (dry)" (Table 11) are included. Table 11 does not split sorghum into grain and sweet, so both of its sorghum rows are included; Tables 12 and 22 use the "- grain" row. All onion rows (dry, green, seed) and all alfalfa rows are included. "Grains (small)" from Table 11 is included because its rows cover small cereals, one of them for Pakistan.
- Only numeric values, short labels and footnote numbers were taken from FAO-56. Footnote texts are paraphrased here, not copied.
