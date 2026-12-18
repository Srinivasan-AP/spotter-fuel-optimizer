# CSV Analysis (Milestone 1)

File: `data/fuel-prices-for-be-assessment.csv` (ASCII, CRLF, 8,151 data rows). Reproduce with `python scripts/inspect_csv.py`.

## Columns
| Column | Type | Meaning / notes |
|---|---|---|
| OPIS Truckstop ID | int | Station identifier. 6,738 unique across 8,151 rows. |
| Truckstop Name | str | Free text, inconsistent per ID (227 IDs have >1 name variant, e.g. "PILOT TRAVEL CENTER #31" vs "...CENTERS #31"). |
| Address | str | NOT a street address. Mostly highway + exit ("I-44, EXIT 283 & US-69"); 8 rows start with a street number; 41 are mile-marker style. |
| City | str | 1,256 values have padding whitespace -> must strip. |
| State | str | 57 distinct codes: 48 US states, plus 9 Canadian provinces (620 rows). No DC, AK, HI. |
| Rack ID | int | OPIS wholesale "rack" pricing region (306 values, up to 6 states each). Not a location. |
| Retail Price | float | USD/gallon, 2.687 - 6.399, median 3.432. No zero/negative values. |

## Data quality
- Missing/blank values: **none** in any column.
- Exact duplicate rows: 26.
- 678 station IDs appear more than once; 597 of those have differing prices; address/city/state never differ within an ID. The file gives no date or fuel-grade column, so *why* prices differ is unknown.
- Canadian rows (620) are outside a USA-only API: exclude and report.
- Price outliers (e.g. $6.399 Jacumba CA, $6.039 Phoenix AZ) look plausible, not errors; do not drop silently.

## KEY FINDING: no coordinates
There is no latitude/longitude column. Locations are only (highway/exit text, city, state). Consequences:
1. Station positions cannot be taken from the CSV; they must be derived from an external, verifiable source.
2. Highway+exit text will not geocode reliably with free geocoders; **city+state centroid** is the only honestly achievable precision (3,813 unique US city/state pairs).
3. City-centroid error can be several miles (larger for big cities), so route matching needs a tolerance corridor, and every station must carry a `geo_precision` flag. Stations whose city cannot be matched are excluded and counted, never guessed.

## Decisions proposed (need user confirmation where marked)
1. Normalize: strip whitespace; drop exact duplicates; one station per OPIS ID; canonical name = most frequent variant.
2. Price per station: collapse multiple rows. Proposed default **median** (configurable). **[CONFIRM]** - minimum would be optimistic, mean is skewed by outliers.
3. Exclude Canadian provinces from the optimizer's station set (keep in raw import table, flagged).
4. Geocoding: join city+state to a free US gazetteer (e.g. US Census Gazetteer "places" file, public domain) at import time. **[BLOCKED/CONFIRM]** the sandbox has no network, so the gazetteer must be supplied by the user or downloaded in an environment with network access. Fallback: Nominatim at 1 req/s, ~1 hour for 3,813 lookups, cached to disk.
5. Route matching: project each candidate station onto the route polyline locally (no per-station API calls); keep stations within a corridor (starting proposal: 10 miles, tunable); use projected along-route distance as the station's position.
