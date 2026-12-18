"""Routing provider abstraction. Exactly ONE directions call is made per (cached) start/finish pair.

OSRM public demo server (router.project-osrm.org) is meant for light, non-commercial demo use: no SLA, usage
policy forbids heavy traffic, and it only serves the driving profile. For anything beyond the assessment demo,
self-host OSRM or point OSRM_BASE_URL at a hosted instance. To add another provider (e.g. OpenRouteService),
subclass RoutingProvider and set ROUTING_PROVIDER to its dotted path.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

import httpx
from django.conf import settings
from django.core.cache import cache
from django.utils.module_loading import import_string

from ..exceptions import ProviderTimeoutError, ProviderUnavailableError, RouteNotFoundError
from .geo import METERS_PER_MILE, LatLon


@dataclass(frozen=True)
class RouteResult:
    coords: Tuple[LatLon, ...]  # (lat, lon) along the driven route
    distance_miles: float
    duration_minutes: float
    provider: str


class RoutingProvider:
    name = "base"

    def route(self, start: LatLon, finish: LatLon) -> RouteResult:  # pragma: no cover - interface
        raise NotImplementedError


class OSRMProvider(RoutingProvider):
    name = "osrm"

    def __init__(self, base_url: Optional[str] = None, client: Optional[httpx.Client] = None,
                 timeout: Optional[float] = None, profile: Optional[str] = None):
        self.base_url = (base_url or settings.OSRM_BASE_URL).rstrip("/")
        self.profile = profile or settings.OSRM_PROFILE
        self.timeout = timeout if timeout is not None else settings.OSRM_TIMEOUT_SECONDS
        self._client = client

    def route(self, start: LatLon, finish: LatLon) -> RouteResult:
        url = f"{self.base_url}/route/v1/{self.profile}/{start[1]:.6f},{start[0]:.6f};{finish[1]:.6f},{finish[0]:.6f}"
        params = {"overview": "full", "geometries": "geojson", "steps": "false", "alternatives": "false"}
        client = self._client or httpx.Client(timeout=self.timeout, headers={"User-Agent": "spotter-fuel-optimizer/1.0"})
        try:
            resp = client.get(url, params=params)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Routing provider timed out", {"provider": self.name}) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(f"Routing provider unreachable: {exc.__class__.__name__}", {"provider": self.name}) from exc
        finally:
            if self._client is None:
                client.close()

        if resp.status_code == 429:
            raise ProviderUnavailableError("Routing provider rate-limited the request (public OSRM demo server?)",
                                           {"provider": self.name, "status": 429})
        try:
            data = resp.json()
        except ValueError:
            data = {}
        code = data.get("code")
        if code == "NoRoute":
            raise RouteNotFoundError("No drivable route between start and finish", {"provider": self.name})
        if code in ("NoSegment", "InvalidQuery"):
            raise RouteNotFoundError(f"Start or finish is not near a drivable road ({code})", {"provider": self.name})
        if resp.status_code != 200 or code != "Ok" or not data.get("routes"):
            raise ProviderUnavailableError(f"Unexpected routing provider response (HTTP {resp.status_code}, code={code})",
                                           {"provider": self.name, "status": resp.status_code})
        route = data["routes"][0]
        coords = tuple((lat, lon) for lon, lat in route["geometry"]["coordinates"])
        if len(coords) < 2:
            raise RouteNotFoundError("Routing provider returned an empty geometry", {"provider": self.name})
        return RouteResult(coords=coords, distance_miles=route["distance"] / METERS_PER_MILE,
                           duration_minutes=route["duration"] / 60.0, provider=self.name)


def get_provider() -> RoutingProvider:
    return import_string(settings.ROUTING_PROVIDER)()


def _key(start: LatLon, finish: LatLon, provider: RoutingProvider) -> str:
    return "route:%s:%.4f,%.4f:%.4f,%.4f" % (provider.name, start[0], start[1], finish[0], finish[1])


def get_route(start: LatLon, finish: LatLon, provider: Optional[RoutingProvider] = None) -> Tuple[RouteResult, bool]:
    """Return (route, was_cached). Identical start/finish (to ~10 m) is served from cache: zero external calls."""
    provider = provider or get_provider()
    key = _key(start, finish, provider)
    hit = cache.get(key)
    if hit is not None:
        return hit, True
    result = provider.route(start, finish)
    cache.set(key, result, settings.ROUTE_CACHE_SECONDS)
    return result, False
