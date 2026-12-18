"""Test doubles. Route data is MOCKED (no network): a straight meridian so along-route miles are exact."""
from optimizer.exceptions import ProviderTimeoutError, ProviderUnavailableError, RouteNotFoundError
from optimizer.services.geo import MILES_PER_DEG_LAT, haversine_miles
from optimizer.services.routing import RouteResult, RoutingProvider


def meridian_route(lat0, lat1, lon, step=0.1):
    n = int(round(abs(lat1 - lat0) / step))
    sign = 1 if lat1 >= lat0 else -1
    return [(lat0 + sign * step * i, lon) for i in range(n + 1)]


def miles_at_lat(lat, lat0):
    """Exact along-route miles of a point at `lat` on a meridian route starting at `lat0`."""
    return (lat - lat0) * MILES_PER_DEG_LAT


class FakeProvider(RoutingProvider):
    name = "fake"
    calls = 0
    coords = None  # list of (lat, lon) set by tests
    raises = None  # exception instance to raise

    def route(self, start, finish):
        type(self).calls += 1
        if type(self).raises:
            raise type(self).raises
        c = tuple(type(self).coords)
        d = sum(haversine_miles(*a, *b) for a, b in zip(c, c[1:]))
        return RouteResult(coords=c, distance_miles=d, duration_minutes=d, provider="fake")

    @classmethod
    def reset(cls, coords=None, raises=None):
        cls.calls, cls.coords, cls.raises = 0, coords, raises


__all__ = ["FakeProvider", "meridian_route", "miles_at_lat", "ProviderTimeoutError", "ProviderUnavailableError", "RouteNotFoundError"]
