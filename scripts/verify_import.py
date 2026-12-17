"""Check imported station rows against the supplied CSV median policy."""
import csv, os, statistics, sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
import django
django.setup()
from optimizer.models import Station
CANADA={"ON","AB","BC","MB","SK","QC","NS","NB","YT"}
path="data/fuel-prices-for-be-assessment.csv"
rows=list(csv.DictReader(open(path,newline="",encoding="utf-8-sig")))
seen=set(); grouped=defaultdict(list)
for r in rows:
    r={k:(v or "").strip() for k,v in r.items()}; key=tuple(r.items())
    if key in seen: continue
    seen.add(key)
    if r["State"] not in CANADA: grouped[int(r["OPIS Truckstop ID"])].append(Decimal(r["Retail Price"]))
errors=[]; checked=0
for station in Station.objects.all():
    expected=Decimal(str(statistics.median(grouped[station.station_id]))).quantize(Decimal("0.00001"))
    checked+=1
    if station.price!=expected: errors.append((station.station_id,str(station.price),str(expected)))
canadian=Station.objects.filter(state__in=CANADA).count()
print(f"stations_checked={checked} median_mismatches={len(errors)} persisted_canadian_rows={canadian}")
if errors: print("first_mismatches=",errors[:5])
if errors or canadian: raise SystemExit(1)
