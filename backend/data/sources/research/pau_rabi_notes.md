# PAU Rabi variety calendar: sources and notes

File: `pau_rabi_variety_calendar.csv` (152 data rows, UTF-8, one header row). Compiled 2026-12-17.

## Sources used (all retrieved 2026-12-17)

| Source | URL | Edition | Used for |
|---|---|---|---|
| PAU, *Package of Practices for Crops of Punjab – Rabi 2025-26* (Vol. 42 No. 2, August 2025; finalised at the Research and Extension Specialists Workshop, 21-22 Aug 2025; 184 PDF pages) | https://www.pau.edu/content/ccil/pf/pp_rabi.pdf | Rabi 2025-26 (cover and front matter checked) | wheat, barley, spring maize, gram, lentil, field pea, toria, raya, gobhi sarson, African sarson, taramira, sunflower, autumn sugarcane, berseem, oats, autumn-sugarcane intercrop table, multiple-cropping notes |
| PAU, *Package of Practices for Cultivation of Vegetables 2021* (July 2021; workshops of 7 Jan 2021 and 6 Jul 2021; 208 PDF pages) | https://www.pau.edu/content/ccil/pf/pp_veg.pdf | 2021 (newest vegetable edition found) | potato (chapter 33) and the potato scientific name (Appendix I) |

The PDFs were read page by page (text extraction plus page images for tables). Every evidence quote in the CSV was checked by script against the extracted text of the PDF it cites, and every maturity number was checked against the text that follows the variety heading (by script, except Sunehri (PBW 766), whose heading format the script missed; it was checked by eye).

Search results (Google-type index) still describe `pp_rabi.pdf` as the Rabi 2024-25 edition. The file served on 2026-12-17 is the **Rabi 2025-26** edition. No Rabi 2026-27 edition was found (searched 2026-12-17).

### URLs consulted but not used for values
- https://pau.edu/potato/Potato_cult.php (PAU potato decision-support page): lists commonly grown varieties but gives no maturity, sowing, irrigation or harvest values. Not used.
- Scribd copies of older PAU packages (scribd.com/document/636740969, scribd.com/document/698119881, es.scribd.com/doc/101806419): unofficial copies of older editions. Not used.
- https://pau.edu/content/ccil/pf/pau_pub_2026.pdf (publications list): seen in search results only, not opened.

### URLs that failed
- None. WebFetch could not read either PDF as text, but it saved both files, and they were read locally.

## Page references
`source_page` gives the PDF page (as counted by a PDF reader) and the page number printed in the book. Rabi PoP: printed = PDF − 8. Vegetable PoP: printed = PDF − 8 for the potato chapter.

## How date windows were converted to MM-DD (PoP wording is kept in `sowing_window_label`)
- "1st/2nd/3rd/4th week of <month>" = days 1-7 / 8-14 / 15-21 / 22 to end of month. The 4th week absorbs days 29-31, so "4th week of November" ends 11-30 and "4th week of December" ends 12-31.
- "Last week of <month>" and "end (of) <month>" = the last 7 days of the month (e.g. 10-25 to 10-31, 11-24 to 11-30). Used as a start bound, this gives the first of those days. Used as an end bound, it gives the month's last day.
- "Mid <month>" = 15th. "First fortnight" = 1-15. "Second fortnight" = 16 to end of month (February: 02-28; 02-29 in leap years).
- "Whole September/October" = whole month. "January" = 01-01 to 01-31. "November to Mid December" = 11-01 to 12-15.
- No window crosses the new year. Rows sown in January-February (PBW 757, spring maize, sunflower, spring potato, the January berseem seed crop) belong to the second calendar year of the Rabi season.

## Rules applied
- Maturity days are copied exactly as printed. The PoP says "matures in (about) N days" and never states the start point, so `maturity_days_reference` says so. For two potato varieties the printed figure is a yield duration ("yields 130 q/acre in 70-90 days", "capable of yielding about 125 q/acre in about 100-110 days"); this is noted on those rows.
- Where the PoP gives one window for a crop (or a variety group), the window is repeated on each variety row, and the notes say "crop-level window".
- Different sowing windows for the same variety are separate rows: wheat by variety group; lentil sub-montane vs other areas; field pea optimum vs extended; gobhi sarson and African sarson direct vs transplanted; sunflower January / delayed to 1st week of February (short-duration hybrids only) / transplanting in 2nd fortnight of February; potato autumn vs spring (plus Kufri Surya's September window); berseem fodder vs two seed-crop windows; oats fodder vs seed crop.
- `irrigation_count` is filled only when the PoP states a number. Wheat, spring maize, autumn sugarcane and berseem give a schedule but no total, so the count is left blank and the schedule is in `irrigation_schedule_text`.
- Scientific names are filled only where a PAU source prints them: *Brassica juncea*, *B. napus*, *B. tournefortii* and *B. campestris* var. toria (Rabi PoP intercrop table, PDF p.83), *Solanum tuberosum* and *Pisum sativum* (vegetable PoP Appendix I; the pea entry is for vegetable pea and is used for field pea). Wheat, barley, maize, gram, lentil, taramira, sunflower, sugarcane, berseem and oats have no scientific name in these PoPs, so the column is blank for them.
- The last 7 rows are system-specific windows from "Table 1: Intercrops in autumn sugarcane" (PDF p.83-84). They name "recommended varieties" rather than a variety (except African sarson PC 6 and potato "Chandermukhi or any other short duration variety"). The table's harvest column cell for gobhi sarson and African sarson looks merged with the raya row ("April"), and the rows say so.

## Crops covered
Wheat (timely sown, special purpose incl. PBW Biscuit 1, durum, late sown, very late sown, rainfed, sowing in standing rice), barley (malt, hulless food, feed), spring maize, gram (desi irrigated, desi rainfed, kabuli), lentil, field pea, toria, raya (incl. canola RLC 3 and RCH 1), gobhi sarson (all four are canola quality), African sarson, taramira, spring sunflower, autumn-planted sugarcane, potato, berseem, oats.

## Not found / gaps
- **Separate "canola" crop**: the PoP has no canola crop of its own. Canola-quality ('00') types are varieties of raya (RLC 3, RCH 1) and gobhi sarson (GSC 6, GSC 7, PGSH 1707, PGSH 2155), and are marked in `variety_category`. The PoP's canola list (PDF p.55) omits PGSH 2155, but that variety's own description calls it canola quality.
- **Sugarcane maturity days**: not given. The crushing schedule (December-January for the autumn plant crop) is used as the harvest period. Spring-planted sugarcane (mid-February to end of March) and mid-late varieties were left out because they are not autumn-planted.
- **Berseem and oats** are fodder crops with cutting schedules, not maturity days, so maturity is blank. Cutting times are in `harvest_period_text` / `stage_timing_text`.
- **Harvest dates** are rarely printed. Exceptions: field pea "3rd week of March"; raya and taramira "mature in March"; gobhi sarson and African sarson "first fortnight of April"; the intercrop table (wheat mid-April, toria and potato end of December, raya and gram April); the multiple-cropping chapter (wheat harvest in last week of April, sunflower sown in early January vacates the field in mid-May, potato harvested about 12 weeks after sowing in end-December).
- **Potato**: the newest PAU vegetable package found on pau.edu is the 2021 edition, so potato values are older than the Rabi 2025-26 values. The vegetable PoP gives no variety-specific regions. The PoP names only Kufri Jyoti as suitable for spring planting, but the spring window is crop-level, so it is repeated on every variety with a note.
- **Not included**: sunflower PSH 569 (named in the sowing advice for the 1st-week-of-February window but not described in the hybrid list), and sunflower hybrids listed as "not tested by PAU" or "other hybrids in cultivation" (Pioneer 64 A 57, Champ, Armony Gold, NSFH-1001). Also not included: spring maize P31Y45 (listed under "Avoid cultivation of unrecommended varieties"), sugarcane Co 89003 ("Unrecommended variety"), and the wheat and barley varieties in the "notified at National (Zonal) level" tables (PDF p.31 and p.34), which are not PAU recommendations and have no maturity or sowing data.
- **Crops in the Rabi PoP but outside this task**: linseed, sugarbeet, summer moong and mash, minor millets, ryegrass, shaftal, lucerne, senji, and the spice/medicinal crops.

## Caveats
- **Wheat**: the sowing-period table (PDF p.13) assigns windows to groups of varieties. Each variety's window comes from that table. Unnat PBW 550 and PBW RS1 also have the window in their own text.
- **Gram**: desi varieties other than PBG 10 and PBG 5 get higher seed rates for sowing in the second fortnight of November (27 kg/acre) and the first fortnight of December (36 kg/acre). This implies late sowing is possible, but the PoP does not recommend it as a window, so it is in the notes only.
- **Berseem**: where the weed itsit is serious, the PoP advises delaying sowing to the second week of October (noted, no separate row).
- **Taramira**: the pest section advises sowing in the second week of October against green peach aphid (noted).
- **Raya**: the mustard-aphid IPM advises sowing preferably up to the 3rd week of October (noted).
- **Rabi PoP's own scope**: it covers irrigated and rainfed Punjab with district or area restrictions as quoted in `region_scope`. Its "humid areas" for gram are Gurdaspur, Hoshiarpur, Ropar, SBS Nagar, Tarn Taran and Amritsar.
