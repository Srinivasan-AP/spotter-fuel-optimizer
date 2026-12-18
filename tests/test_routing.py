import httpx
import pytest

from optimizer.exceptions import ProviderTimeoutError, ProviderUnavailableError, RouteNotFoundError
from optimizer.services.routing import OSRMProvider, get_route
from tests.fakes import FakeProvider, meridian_route


def provider(handler):
    return OSRMProvider(base_url="http://osrm.test", client=httpx.Client(transport=httpx.MockTransport(handler)))


OK = {"code": "Ok", "routes": [{"distance": 160934.4, "duration": 6000.0,
                                  "geometry": {"type": "LineString", "coordinates": [[-97.0, 30.0], [-97.0, 31.0], [-96.5, 31.5]]}}]}


def test_osrm_success_parses_geojson_and_units_and_builds_url():
    seen = {}

    def handler(req):
        seen["url"], seen["q"] = str(req.url), dict(req.url.params)
        return httpx.Response(200, json=OK)

    r = provider(handler).route((30.0, -97.0), (31.5, -96.5))
    assert "/route/v1/driving/-97.000000,30.000000;-96.500000,31.500000" in seen["url"]
    assert seen["q"]["geometries"] == "geojson" and seen["q"]["overview"] == "full"
    assert r.coords == ((30.0, -97.0), (31.0, -97.0), (31.5, -96.5))  # lon/lat swapped to lat/lon
    assert r.distance_miles == pytest.approx(100.0) and r.duration_minutes == pytest.approx(100.0)


def test_osrm_no_route():
    with pytest.raises(RouteNotFoundError):
        provider(lambda r: httpx.Response(200, json={"code": "NoRoute"})).route((30, -97), (31, -97))


def test_osrm_no_segment_means_not_near_road():
    with pytest.raises(RouteNotFoundError):
        provider(lambda r: httpx.Response(400, json={"code": "NoSegment"})).route((30, -97), (31, -97))


def test_osrm_rate_limit_and_server_error_map_to_provider_error():
    with pytest.raises(ProviderUnavailableError) as e:
        provider(lambda r: httpx.Response(429, text="slow down")).route((30, -97), (31, -97))
    assert e.value.details["status"] == 429
    with pytest.raises(ProviderUnavailableError):
        provider(lambda r: httpx.Response(500, text="boom")).route((30, -97), (31, -97))


def test_osrm_timeout_and_connection_errors():
    def timeout(req):
        raise httpx.ReadTimeout("t", request=req)

    def refused(req):
        raise httpx.ConnectError("c", request=req)

    with pytest.raises(ProviderTimeoutError):
        provider(timeout).route((30, -97), (31, -97))
    with pytest.raises(ProviderUnavailableError):
        provider(refused).route((30, -97), (31, -97))


def test_osrm_base_url_is_configurable(settings):
    settings.OSRM_BASE_URL = "http://my-osrm:5000/"
    assert OSRMProvider().base_url == "http://my-osrm:5000"


def test_get_route_caches_so_second_identical_request_makes_no_external_call():
    FakeProvider.reset(coords=meridian_route(30, 31, -97))
    p = FakeProvider()
    _, cached1 = get_route((30, -97), (31, -97), p)
    _, cached2 = get_route((30.00001, -97.00001), (31, -97), p)  # same to ~1 m
    assert (cached1, cached2) == (False, True) and FakeProvider.calls == 1
    get_route((30, -97), (32, -97), p)  # different pair -> new call
    assert FakeProvider.calls == 2
