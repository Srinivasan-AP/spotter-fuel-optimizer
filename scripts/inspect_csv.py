"""Reproducible standard-library profile of the assessment CSV."""
import csv, statistics, sys
from collections import defaultdict
CANADA={"ON","AB","BC","MB","SK","QC","NS","NB","YT"}
path=sys.argv[1] if len(sys.argv)>1 else "data/fuel-prices-for-be-assessment.csv"
with open(path,newline="",encoding="utf-8-sig") as f: rows=list(csv.DictReader(f))
required={"OPIS Truckstop ID","Truckstop Name","Address","City","State","Rack ID","Retail Price"}
if not rows or not required.issubset(rows[0]): raise SystemExit("Unexpected CSV headers")
seen=set(); unique=[]; padded_city_rows=sum((r["City"] or "") != (r["City"] or "").strip() for r in rows)
for row in rows:
    row={key:(value or "").strip() for key,value in row.items()}
    key=tuple(row.items())
    if key not in seen: seen.add(key); unique.append(row)
groups=defaultdict(list)
for row in unique: groups[row["OPIS Truckstop ID"]].append(row)
prices=[float(row["Retail Price"]) for row in rows]
us=[row for row in rows if row["State"] not in CANADA]
print(f"rows={len(rows)} exact_duplicates={len(rows)-len(unique)} unique_station_ids={len(groups)}")
print(f"repeated_station_ids={sum(len(g)>1 for g in groups.values())} repeated_ids_with_price_variation={sum(len({r['Retail Price'] for r in g})>1 for g in groups.values())}")
print(f"canadian_rows={sum(r['State'] in CANADA for r in rows)} US_rows={len(us)}")
print(f"US_city_state_pairs={len({(r['City'].strip().casefold(),r['State'].strip().upper()) for r in us})}")
print(f"blank_cells={sum(not v.strip() for r in rows for v in r.values())}")
print(f"price_min={min(prices):.8f} price_median={statistics.median(prices):.8f} price_max={max(prices):.8f}")
print(f"padded_city_rows={padded_city_rows}")
print("coordinate_columns=none")
