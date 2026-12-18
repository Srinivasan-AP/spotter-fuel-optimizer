"""LIVE smoke test - run on a machine with network access. NOT executed in the build sandbox (network blocked).

Usage:  python scripts/smoke_live.py "Dallas, TX" "Chicago, IL"      (uses the configured DB + OSRM_BASE_URL)
Prints the provider's distance/point count, then the full planner result summary.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from optimizer.models import Station  # noqa: E402
from optimizer.services.planner import plan_trip  # noqa: E402

start, finish = (sys.argv[1:3] + ["Dallas, TX", "Chicago, IL"])[:2] if len(sys.argv) >= 3 else ("Dallas, TX", "Chicago, IL")
print("located stations in DB:", Station.objects.filter(status="ok").count())
res = plan_trip(start, finish, include_geometry=False)
print(json.dumps({k: res[k] for k in ("route", "fuel", "meta")}, indent=2))
for s in res["fuel_stops"]:
    print(f"mile {s['miles_from_start']:>7}  {s['name']} ({s['city']}, {s['state']})  {s['gallons_purchased']} gal @ {s['price_per_gallon']} = ${s['cost']}")
