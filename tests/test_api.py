from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from optimizer.models import Station
from optimizer.exceptions import ProviderTimeoutError, ProviderUnavailableError, RouteNotFoundError
from optimizer.services.geo import MILES_PER_DEG_LAT
from tests.fakes import FakeProvider, meridian_route, miles_at_lat

URL = "/api/v1/route/optimize/"
START, FINISH = {"lat": 30.0, "lon": -97.0}, {"lat": 45.0, "lon": -97.0}  # ~1036 mi due north


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def route():
    FakeProvider.reset(coords=meridian_route(30, 45, -97))


def post(client, **over):
    body = {"start": START, "finish": FINISH, **over}
    return client.post(URL, body, format="json")


@pytest.mark.django_db
def test_full_plan_matches_hand_computed_costs(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.500000")
    station_factory(2, 40.0, -97.0, "3.000000")
    station_factory(3, 43.0, -97.0, "4.000000")
    r = post(client)
    assert r.status_code == 200
    d = r.json()
    L = 15 * MILES_PER_DEG_LAT
    assert d["route"]["distance_miles"] == pytest.approx(L, abs=0.01)
    assert [s["station_id"] for s in d["fuel_stops"]] == [1, 2]
    a, b = miles_at_lat(36, 30), miles_at_lat(40, 30)
    gal_a = ((b - a) - (500 - a)) / 10   # buy just enough at A to reach cheaper B (arrive at A with 500-a miles)
    gal_b = (L - b) / 10                  # B is the cheapest within reach of the finish: buy only the shortfall
    assert Decimal(d["fuel_stops"][0]["gallons_purchased"]) == pytest.approx(Decimal(str(gal_a)), abs=Decimal("0.002"))
    assert Decimal(d["fuel_stops"][1]["gallons_purchased"]) == pytest.approx(Decimal(str(gal_b - 0)), abs=Decimal("0.002"))
    expected = round(gal_a * 3.5, 2) + round(gal_b * 3.0, 2)
    assert float(d["fuel"]["total_cost"]) == pytest.approx(expected, abs=0.02)
    # total == sum of listed stop costs
    assert Decimal(d["fuel"]["total_cost"]) == sum(Decimal(s["cost"]) for s in d["fuel_stops"])


@pytest.mark.django_db
def test_fuel_accounting_purchased_vs_consumed_and_disclosures(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.500000")
    station_factory(2, 40.0, -97.0, "3.000000")
    d = post(client).json()
    f = d["fuel"]
    assert f["initial_tank_cost_excluded"] is True and f["initial_tank_gallons"] == 50
    balance = Decimal(f["gallons_consumed"]) - 50 + Decimal(f["gallons_remaining_at_destination"])
    assert abs(Decimal(f["gallons_purchased"]) - balance) < Decimal("0.002")  # purchased = consumed - initial + leftover
    assert any("initial full 50-gallon tank" in n for n in d["notes"])
    assert d["fuel_stops"][0]["location_precision"] == "city_centroid_approximate"
    assert f["vehicle"] == {"range_miles": 500.0, "mpg": 10.0, "tank_gallons": 50.0}


@pytest.mark.django_db
def test_short_route_needs_no_stops_and_costs_zero(client, station_factory):
    FakeProvider.reset(coords=meridian_route(30, 34, -97))  # ~276 mi
    station_factory(1, 32.0, -97.0, "3.000000")
    d = post(client, finish={"lat": 34.0, "lon": -97.0}).json()
    assert d["fuel_stops"] == [] and d["fuel"]["total_cost"] == "0.00"
    assert d["fuel"]["gallons_purchased"] == "0.000"


@pytest.mark.django_db
def test_single_routing_call_and_cache_hit_on_repeat(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.5")
    station_factory(2, 40.0, -97.0, "3.0")
    r1 = post(client).json()
    r2 = post(client).json()
    assert FakeProvider.calls == 1
    assert (r1["meta"]["external_routing_calls"], r2["meta"]["external_routing_calls"]) == (1, 0)
    assert r2["meta"]["route_served_from_cache"] is True
    assert r1["fuel"] == r2["fuel"]


@pytest.mark.django_db
def test_corridor_is_configurable_per_request(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.5")
    station_factory(2, 36.5, -96.8, "1.0")  # ~11.5 mi east of route: cheapest but outside default 10 mi corridor
    station_factory(3, 40.0, -97.0, "3.0")
    default = post(client).json()
    assert 2 not in [s["station_id"] for s in default["fuel_stops"]]
    wide = post(client, corridor_miles=20).json()
    assert 2 in [s["station_id"] for s in wide["fuel_stops"]]
    assert wide["meta"]["corridor_miles"] == 20 and wide["meta"]["stations_in_corridor"] == 3
    assert default["meta"]["stations_in_corridor"] == 2


@pytest.mark.django_db
def test_unlocated_stations_are_never_used(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.5")
    station_factory(2, 40.0, -97.0, "3.0")
    station_factory(9, None, None, "0.5", status=Station.Status.UNMATCHED)
    station_factory(8, 37.0, -97.0, "0.5", status=Station.Status.NON_US)
    d = post(client).json()
    assert {s["station_id"] for s in d["fuel_stops"]} == {1, 2}


@pytest.mark.django_db
def test_infeasible_when_gap_exceeds_range(client, route, station_factory):
    station_factory(1, 31.0, -97.0, "3.5")
    station_factory(2, 44.0, -97.0, "3.0")
    r = post(client)
    assert r.status_code == 422
    e = r.json()["error"]
    assert e["code"] == "no_feasible_fuel_plan" and e["details"]["gap_end_mile"] > e["details"]["gap_start_mile"] + 500 - 1
    assert "corridor_miles" in e["details"]["hint"]


@pytest.mark.django_db
def test_infeasible_with_empty_station_table_gives_import_hint(client, route):
    e = post(client).json()["error"]
    assert e["code"] == "no_feasible_fuel_plan" and "import_gazetteer" in e["details"]["hint"]


@pytest.mark.parametrize("body", [{"finish": FINISH}, {"start": START}, {}, {"start": "", "finish": FINISH},
                                  {"start": START, "finish": FINISH, "corridor_miles": 0.5},
                                  {"start": START, "finish": FINISH, "corridor_miles": 500},
                                  {"start": START, "finish": FINISH, "corridor_miles": "abc"},
                                  {"start": 5, "finish": FINISH}])
@pytest.mark.django_db
def test_validation_errors_are_400_with_envelope(client, route, body):
    r = client.post(URL, body, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "validation_error"


@pytest.mark.django_db
def test_unresolvable_text_is_422_when_geocoder_disabled(client, route):
    r = post(client, start="1600 Pennsylvania Ave NW, Washington")
    assert r.status_code == 422 and r.json()["error"]["code"] == "location_unresolved"
    assert FakeProvider.calls == 0  # failed before any external routing call


@pytest.mark.django_db
def test_object_missing_lon_and_out_of_range(client, route):
    assert post(client, start={"lat": 30}).status_code == 422
    assert post(client, start="95,-97").status_code == 422


@pytest.mark.django_db
def test_outside_usa_rejected_before_routing(client, route):
    r = post(client, finish={"lat": 51.5, "lon": -0.12})  # London
    assert r.status_code == 422 and r.json()["error"]["code"] == "outside_usa"
    assert FakeProvider.calls == 0


@pytest.mark.django_db
def test_city_state_resolves_locally_without_external_call(client, place_factory, station_factory):
    place_factory("1", "TX", "Austin city", "austin", 30.0, -97.0)
    place_factory("2", "MN", "Minneapolis city", "minneapolis", 45.0, -97.0)
    FakeProvider.reset(coords=meridian_route(30, 45, -97))
    station_factory(1, 36.0, -97.0, "3.5")
    station_factory(2, 40.0, -97.0, "3.0")
    d = post(client, start="Austin, TX", finish="Minneapolis MN").json()
    assert d["route"]["start"]["resolved_by"] == "gazetteer" and d["route"]["start"]["label"] == "Austin city, TX"
    assert d["meta"]["external_geocoding_calls"] == 0 and d["meta"]["external_routing_calls"] == 1


@pytest.mark.django_db
def test_lat_lon_string_form(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.5")
    station_factory(2, 40.0, -97.0, "3.0")
    assert post(client, start="30.0,-97.0", finish="45.0, -97.0").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("exc,status,code", [
    (RouteNotFoundError("none"), 422, "no_route"),
    (ProviderTimeoutError("slow"), 504, "routing_timeout"),
    (ProviderUnavailableError("down"), 502, "routing_provider_error"),
])
def test_provider_failures_map_to_http_errors(client, exc, status, code):
    FakeProvider.reset(raises=exc)
    r = post(client)
    assert r.status_code == status and r.json()["error"]["code"] == code


@pytest.mark.django_db
def test_map_geojson_and_geometry_toggle(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.5")
    station_factory(2, 40.0, -97.0, "3.0")
    d = post(client).json()
    kinds = [f["properties"]["kind"] for f in d["map"]["features"]]
    assert kinds[0] == "route" and kinds.count("fuel_stop") == 2 and {"start", "finish"} <= set(kinds)
    line = d["map"]["features"][0]["geometry"]
    assert line["type"] == "LineString" and line["coordinates"][0] == [-97.0, 30.0]  # GeoJSON is [lon, lat]
    slim = post(client, include_geometry=False).json()
    assert "route" not in [f["properties"]["kind"] for f in slim["map"]["features"]]


@pytest.mark.django_db
def test_median_price_basis_reported(client, route, station_factory):
    station_factory(1, 36.0, -97.0, "3.5", rows=3)
    station_factory(2, 40.0, -97.0, "3.0")
    stops = post(client).json()["fuel_stops"]
    assert stops[0]["price_basis"] == "median" and stops[1]["price_basis"] == "single_row"


@pytest.mark.django_db
def test_health_endpoint_and_method_not_allowed(client, station_factory):
    station_factory(1, 36.0, -97.0, "3.5")
    h = client.get("/api/v1/health/").json()
    assert h["status"] == "ok" and h["usable_stations"] == 1
    assert client.get(URL).status_code == 405


@pytest.mark.django_db
def test_invalid_json_is_400(client):
    r = client.post(URL, data="{not json", content_type="application/json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
