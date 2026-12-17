# CSV inspection findings

Source inspected directly: `data/fuel-prices-for-be-assessment.csv` (header columns `OPIS Truckstop ID`, `Truckstop Name`, `Address`, `City`, `State`, `Rack ID`, `Retail Price`). Re-run `python scripts/inspect_csv.py` to reproduce the standard-library profile.

- 8,151 records; no blank cells; no latitude/longitude fields.
- 26 duplicate records after normalizing surrounding whitespace; 8,125 remain.
- 6,738 unique station IDs; after exact-record removal, 677 IDs still have multiple rows, and 597 of those have differing supplied prices.
- 620 rows use Canadian province codes; 7,531 rows remain in the US scope before city matching.
- 3,808 distinct trimmed US city/state pairs.
- Retail prices range from $2.68733333 to $6.399; overall median $3.43233333. These are source data values, with no price date or fuel grade.
- Address is usually highway/exit text, not a reliable street address. Rack ID is a wholesale pricing region, not a station coordinate.

## Coordinate and matching policy

No station coordinates are present in the source. The import joins trimmed city/state labels to Census Gazetteer Places internal points and stores the approximate place-level coordinate. It never geocodes highway/exit text or generates guessed coordinates. Any city/state with no unique Census place match is skipped and included in the importer summary. The importer takes the median price for each repeated station ID and a most frequent name variant.

A place internal point is not the truckstop position. Route candidates are matched by distance to a route polyline using a configurable 15-mile corridor. The match is only a candidate heuristic: city-sized spatial error can include unrelated stations or miss real on-route stops. Access roads and per-stop detours are not routed individually.

## Profiling checkpoint

The directly inspected totals correct earlier handoff estimates: 3,808 US city/state pairs (not 3,813), and 677 repeated IDs after exact duplicates are removed. The CSV itself does not provide enough information to determine why repeated prices differ.
