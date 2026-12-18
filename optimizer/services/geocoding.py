"""Resolve request locations to coordinates while using as few external calls as possible.

Accepted inputs, in order of cost:
  1. {"lat": .., "lon": ..} or "lat,lon"          -> no lookup at all
  2. "City, ST" (e.g. "Dallas, TX")               -> local gazetteer table, no external call
  3. any other text                               -> Nominatim, ONLY if GEOCODER=nominatim (off by default)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

import httpx
from django.conf import settings

from ..exceptions import LocationError, OutOfCoverageError
from ..models import Place
from ..places import build_index, lookup
from ..text import city_key, squash_ws

_COORD_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
_CITY_ST_RE = re.compile(r"^(?P<city>.+?)\s*,?\s+(?P<st>[A-Za-z]{2})$")


@dataclass(frozen=True)
class Location:
    lat: float
    lon: float
    label: str
    source: str  # 'coordinates' | 'gazetteer' | 'nominatim'


class NominatimGeocoder:
    """Optional. Respect the Nominatim usage policy (1 req/s, identify your app via NOMINATIM_USER_AGENT)."""

    def __init__(self, client: Optional[httpx.Client] = None):
        self._client = client

    def geocode(self, text: str) -> Optional[Location]:
        client = self._client or httpx.Client(timeout=10, headers={"User-Agent": settings.NOMINATIM_USER_AGENT})
        try:
            r = client.get(f"{settings.NOMINATIM_BASE_URL.rstrip('/')}/search",
                           params={"q": text, "format": "jsonv2", "limit": 1, "countrycodes": "us"})
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LocationError(f"Geocoder unavailable: {exc.__class__.__name__}", {"input": text}) from exc
        finally:
            if self._client is None:
                client.close()
        if not data:
            return None
        return Location(float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name", text), "nominatim")


def validate_us_bounds(loc: Location, which: str) -> None:
    b = settings.US_BOUNDS
    if not (b["min_lat"] <= loc.lat <= b["max_lat"] and b["min_lon"] <= loc.lon <= b["max_lon"]):
        raise OutOfCoverageError(
            f"{which} ({loc.lat:.4f}, {loc.lon:.4f}) is outside the supported continental-USA area",
            {"field": which, "lat": loc.lat, "lon": loc.lon, "bounds": b},
        )


def resolve_location(value: Any, which: str, geocoder: Optional[NominatimGeocoder] = None) -> Location:
    if isinstance(value, dict):
        try:
            lat, lon = float(value["lat"]), float(value.get("lon", value.get("lng")))
        except (KeyError, TypeError, ValueError):
            raise LocationError(f"{which}: object form needs numeric 'lat' and 'lon'", {"field": which})
        loc = Location(lat, lon, f"{lat:.5f},{lon:.5f}", "coordinates")
    elif isinstance(value, str) and value.strip():
        text = squash_ws(value)
        m = _COORD_RE.match(text)
        if m:
            loc = Location(float(m[1]), float(m[2]), text, "coordinates")
        else:
            loc = _from_gazetteer(text) or _from_external(text, which, geocoder)
    else:
        raise LocationError(f"{which} must be 'lat,lon', 'City, ST' or an object with lat/lon", {"field": which})
    if not (-90 <= loc.lat <= 90 and -180 <= loc.lon <= 180):
        raise LocationError(f"{which}: coordinates out of range", {"field": which})
    validate_us_bounds(loc, which)
    return loc


def _from_gazetteer(text: str) -> Optional[Location]:
    t = re.sub(r",?\s*(usa|us|united states)$", "", text, flags=re.I)
    m = _CITY_ST_RE.match(t)
    if not m:
        return None
    st = m["st"].upper()
    places = list(Place.objects.filter(state=st, name_key=city_key(m["city"])))
    if not places:  # tiered fallback for 'Nashville', 'Boise', 'Mc Calla', ... (state-wide index, built only on a miss)
        places = lookup(build_index(Place.objects.filter(state=st)), st, m["city"])
    if not places:
        return None
    p = max(places, key=lambda x: x.land_sq_mi)
    return Location(p.latitude, p.longitude, f"{p.name}, {p.state}", "gazetteer")


def _from_external(text: str, which: str, geocoder: Optional[NominatimGeocoder]) -> Location:
    if geocoder is None and settings.GEOCODER == "nominatim":
        geocoder = NominatimGeocoder()
    if geocoder is None:
        raise LocationError(
            f"Cannot resolve '{text}'. Use 'lat,lon', {{lat, lon}} or 'City, ST' (external geocoding is disabled; "
            "set GEOCODER=nominatim to enable)",
            {"field": which, "input": text},
        )
    loc = geocoder.geocode(text)
    if loc is None:
        raise LocationError(f"Could not geocode '{text}'", {"field": which, "input": text})
    return loc
