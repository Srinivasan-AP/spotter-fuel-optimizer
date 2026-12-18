"""Larger synthetic dataset: correctness of the grid matcher vs brute force, and a generous performance budget.

Everything here is SYNTHETIC (random coordinates); it exercises scale, not real-world geography.
"""
import math
import random
import time

import pytest
from rest_framework.test import APIClient

from optimizer.models import Station
from optimizer.services.geo import MILES_PER_DEG_LAT, RouteIndex
from tests.fakes import FakeProvider


def wiggly_route(n=20000, start=(33.0, -118.0), end=(41.0, -74.0), amp=0.6):
    pts = []
    for i in range(n):
        t = i / (n - 1)
        pts.append((start[0] + (end[0] - start[0]) * t + amp * math.sin(t * 40), start[1] + (end[1] - start[1]) * t))
    return pts


def brute_match(coords, lat, lon, tol):
    coslat = math.cos(math.radians(lat))
    best = None
    cum = 0.0
    for (la1, lo1), (la2, lo2) in zip(coords, coords[1:]):
        from optimizer.services.geo import haversine_miles
        seg_len = haversine_miles(la1, lo1, la2, lo2)
        ax, ay = (lo1 - lon) * coslat * MILES_PER_DEG_LAT, (la1 - lat) * MILES_PER_DEG_LAT
        bx, by = (lo2 - lon) * coslat * MILES_PER_DEG_LAT, (la2 - lat) * MILES_PER_DEG_LAT
        dx, dy = bx - ax, by - ay
        s2 = dx * dx + dy * dy
        t = 0 if s2 == 0 else max(0, min(1, -(ax * dx + ay * dy) / s2))
        d = math.hypot(ax + t * dx, ay + t * dy)
        if best is None or d < best[0] - 1e-9:
            best = (d, cum + t * seg_len)
        cum += seg_len
    return best if best and best[0] <= tol else None


def test_grid_matcher_agrees_with_brute_force_on_random_points():
    rnd = random.Random(5)
    route = wiggly_route(n=3000)
    idx = RouteIndex(route, 10)
    checked = hits = 0
    for _ in range(250):
        base = rnd.choice(route)
        lat, lon = base[0] + rnd.uniform(-0.3, 0.3), base[1] + rnd.uniform(-0.3, 0.3)
        want, got = brute_match(route, lat, lon, 10), idx.match(lat, lon)
        checked += 1
        if want is None:
            assert got is None
        else:
            hits += 1
            assert got is not None
            assert got.distance_miles == pytest.approx(want[0], abs=1e-6)
            assert got.position_miles == pytest.approx(want[1], abs=1e-4)
    assert hits > 50  # the sample really exercised both inside/outside-corridor cases


@pytest.mark.django_db
def test_full_request_on_6700_stations_and_20000_point_route_is_fast_and_valid():
    rnd = random.Random(11)
    route = wiggly_route(20000)
    stations = []
    for i in range(6700):
        if i < 1800:  # on/near the route
            lat, lon = rnd.choice(route)
            lat += rnd.uniform(-0.1, 0.1)
            lon += rnd.uniform(-0.1, 0.1)
        else:
            lat, lon = rnd.uniform(25, 48), rnd.uniform(-123, -70)
        p = round(rnd.uniform(2.7, 4.5), 4)
        stations.append(Station(opis_id=i + 1, name=f"S{i}", address="x", city="c", state="TX", rack_id=1, price=p,
                                price_min=p, price_max=p, price_rows=1, latitude=lat, longitude=lon,
                                geo_precision="city_centroid", status=Station.Status.OK))
    Station.objects.bulk_create(stations)
    FakeProvider.reset(coords=route)

    t0 = time.perf_counter()
    r = APIClient().post("/api/v1/route/optimize/", {"start": {"lat": 33.0, "lon": -118.0}, "finish": {"lat": 41.0, "lon": -74.0}},
                         format="json")
    elapsed = time.perf_counter() - t0
    assert r.status_code == 200, r.content[:300]
    d = r.json()
    print(f"\n[scale] route_miles={d['route']['distance_miles']} stops={len(d['fuel_stops'])} "
          f"in_corridor={d['meta']['stations_in_corridor']} elapsed={elapsed:.2f}s")
    assert elapsed < 10, f"too slow: {elapsed:.2f}s"  # generous CI-safe budget; typical run is far below
    assert d["meta"]["stations_in_corridor"] > 500
    assert d["route"]["distance_miles"] > 2500
    # physical sanity: stops ordered, within the corridor, fuel never exceeds tank, balance holds
    miles = [s["miles_from_start"] for s in d["fuel_stops"]]
    assert miles == sorted(miles)
    assert all(s["distance_from_route_miles"] <= 10 for s in d["fuel_stops"])
    assert all(float(s["fuel_after_fill_gallons"]) <= 50.001 for s in d["fuel_stops"])
    gaps = [b - a for a, b in zip([0] + miles, miles + [d["route"]["distance_miles"]])]
    assert max(gaps) <= 500.5
    f = d["fuel"]
    assert abs(float(f["gallons_purchased"]) - (float(f["gallons_consumed"]) - 50 + float(f["gallons_remaining_at_destination"]))) < 0.01
    assert d["meta"]["external_routing_calls"] == 1
