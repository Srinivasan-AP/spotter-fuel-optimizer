import httpx
import pytest
from rest_framework.test import APIClient

from optimizer.exceptions import LocationError, OutOfCoverageError
from optimizer.services.geocoding import Location, NominatimGeocoder, resolve_location
from tests.fakes import FakeProvider, meridian_route


def geocoder(handler):
    return NominatimGeocoder(client=httpx.Client(transport=httpx.MockTransport(handler)))


HIT = [{"lat": "35.4676", "lon": "-97.5164", "display_name": "Oklahoma City, Oklahoma, United States"}]


def test_nominatim_parses_result_and_sends_us_only_query():
    seen = {}

    def h(req):
        seen.update(dict(req.url.params))
        return httpx.Response(200, json=HIT)

    loc = geocoder(h).geocode("Oklahoma City")
    assert (loc.lat, loc.lon, loc.source) == (35.4676, -97.5164, "nominatim")
    assert seen["q"] == "Oklahoma City" and seen["countrycodes"] == "us" and seen["limit"] == "1"


def test_nominatim_no_results_returns_none_and_resolve_raises():
    g = geocoder(lambda r: httpx.Response(200, json=[]))
    assert g.geocode("zzzz") is None
    with pytest.raises(LocationError):
        resolve_location("zzzz qqqq", "start", g)


def test_nominatim_http_errors_become_location_error():
    with pytest.raises(LocationError):
        geocoder(lambda r: httpx.Response(503, text="busy")).geocode("x")
    with pytest.raises(LocationError):
        geocoder(lambda r: httpx.Response(200, text="<html>not json")).geocode("x")

    def boom(req):
        raise httpx.ConnectError("no", request=req)

    with pytest.raises(LocationError):
        geocoder(boom).geocode("x")


def test_nominatim_result_outside_usa_rejected():
    g = geocoder(lambda r: httpx.Response(200, json=[{"lat": "51.5", "lon": "-0.12", "display_name": "London"}]))
    with pytest.raises(OutOfCoverageError):
        resolve_location("London", "finish", g)


@pytest.mark.django_db
def test_external_geocoder_not_used_when_disabled_or_for_local_forms(settings, place_factory, monkeypatch):
    settings.GEOCODER = "nominatim"
    called = []
    monkeypatch.setattr(NominatimGeocoder, "geocode", lambda self, t: called.append(t))
    place_factory("1", "TX", "Austin city", "austin", 30.0, -97.0)
    assert resolve_location("Austin, TX", "start").source == "gazetteer"
    assert resolve_location("30.5,-97.5", "start").source == "coordinates"
    assert called == []


@pytest.mark.django_db
def test_api_counts_external_geocoding_calls(settings, monkeypatch, station_factory):
    settings.GEOCODER = "nominatim"
    monkeypatch.setattr(NominatimGeocoder, "geocode",
                        lambda self, t: Location(30.0, -97.0, t, "nominatim") if t == "A" else Location(34.0, -97.0, t, "nominatim"))
    FakeProvider.reset(coords=meridian_route(30, 34, -97))
    r = APIClient().post("/api/v1/route/optimize/", {"start": "A", "finish": "B"}, format="json")
    assert r.status_code == 200
    assert r.json()["meta"]["external_geocoding_calls"] == 2
    assert r.json()["route"]["start"]["resolved_by"] == "nominatim"
