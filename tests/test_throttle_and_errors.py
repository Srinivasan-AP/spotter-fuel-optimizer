import pytest
from rest_framework.test import APIClient
from rest_framework.throttling import AnonRateThrottle

from tests.fakes import FakeProvider, meridian_route

URL = "/api/v1/route/optimize/"
BODY = {"start": {"lat": 30.0, "lon": -97.0}, "finish": {"lat": 34.0, "lon": -97.0}}


@pytest.mark.django_db
def test_throttling_returns_429_with_error_envelope(monkeypatch):
    monkeypatch.setattr(AnonRateThrottle, "THROTTLE_RATES", {"anon": "2/min"})
    FakeProvider.reset(coords=meridian_route(30, 34, -97))
    c = APIClient()
    assert [c.post(URL, BODY, format="json").status_code for _ in range(2)] == [200, 200]
    r = c.post(URL, BODY, format="json")
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "throttled"
    assert FakeProvider.calls == 1  # throttled request never reached the routing layer


@pytest.mark.django_db
def test_default_throttle_rate_is_configured(settings):
    from django.conf import settings as s
    assert s.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["anon"]


@pytest.mark.django_db
def test_non_json_content_type_is_415_envelope():
    r = APIClient().post(URL, data="start=1", content_type="application/x-www-form-urlencoded")
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_media_type"


@pytest.mark.django_db
def test_405_uses_error_envelope():
    r = APIClient().get(URL)
    assert r.status_code == 405 and r.json()["error"]["code"] == "method_not_allowed"


@pytest.mark.django_db
def test_json_array_body_is_400():
    r = APIClient().post(URL, [1, 2], format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "validation_error"


@pytest.mark.django_db
def test_start_equals_finish_zero_length_route_is_handled(station_factory):
    FakeProvider.reset(coords=[(30.0, -97.0), (30.0, -97.0)])
    r = APIClient().post(URL, {"start": {"lat": 30, "lon": -97}, "finish": {"lat": 30, "lon": -97}}, format="json")
    assert r.status_code == 200
    d = r.json()
    assert d["route"]["distance_miles"] == 0 and d["fuel_stops"] == [] and d["fuel"]["total_cost"] == "0.00"


@pytest.mark.django_db
def test_failed_provider_call_is_not_cached():
    from optimizer.exceptions import ProviderUnavailableError

    FakeProvider.reset(raises=ProviderUnavailableError("down"), coords=meridian_route(30, 34, -97))
    c = APIClient()
    assert c.post(URL, BODY, format="json").status_code == 502
    FakeProvider.raises = None
    assert c.post(URL, BODY, format="json").status_code == 200  # recovers: the failure was not cached
    assert FakeProvider.calls == 2


@pytest.mark.django_db
def test_cache_expiry_forces_new_provider_call(settings):
    settings.ROUTE_CACHE_SECONDS = 0  # entries expire immediately
    FakeProvider.reset(coords=meridian_route(30, 34, -97))
    c = APIClient()
    c.post(URL, BODY, format="json")
    c.post(URL, BODY, format="json")
    assert FakeProvider.calls == 2


@pytest.mark.django_db
def test_include_geometry_false_shrinks_payload():
    FakeProvider.reset(coords=meridian_route(30, 34, -97))
    c = APIClient()
    full = len(c.post(URL, BODY, format="json").content)
    slim = len(c.post(URL, {**BODY, "include_geometry": False}, format="json").content)
    assert slim < full
