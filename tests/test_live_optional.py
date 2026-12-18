"""Opt-in tests that need REAL inputs/network. Skipped by default; they are NOT part of the verified results.

  GAZETTEER_FILE=/path/2024_Gaz_place_national.zip pytest tests/test_live_optional.py
  LIVE_OSRM=1 pytest tests/test_live_optional.py      (needs outbound access to OSRM_BASE_URL)
"""
import os
from pathlib import Path

import pytest

from optimizer.importers import import_fuel_prices, import_gazetteer, read_gazetteer_text
from optimizer.models import Station

REAL_CSV = Path(__file__).resolve().parent.parent / "data" / "fuel-prices-for-be-assessment.csv"


@pytest.mark.django_db
@pytest.mark.skipif(not os.environ.get("GAZETTEER_FILE"), reason="set GAZETTEER_FILE to run")
def test_real_gazetteer_locates_most_us_stations():
    import_gazetteer(read_gazetteer_text(os.environ["GAZETTEER_FILE"]))
    s = import_fuel_prices(REAL_CSV.read_text(encoding="utf-8-sig"))
    us = s["unique_stations"] - s["excluded_non_us"]
    print(s["located_city_centroid"], "of", us, s["unmatched_city_sample"])
    assert s["located_city_centroid"] / us > 0.6  # loose floor; the real ratio is reported by the import stats
    for st in Station.objects.filter(status="ok"):
        assert 24 < st.latitude < 50 and -125 < st.longitude < -66


@pytest.mark.skipif(not os.environ.get("LIVE_OSRM"), reason="set LIVE_OSRM=1 to run (needs network)")
def test_live_osrm_route_dallas_to_chicago():
    from optimizer.services.routing import OSRMProvider

    r = OSRMProvider().route((32.7767, -96.7970), (41.8781, -87.6298))
    assert 850 < r.distance_miles < 1100 and len(r.coords) > 100
