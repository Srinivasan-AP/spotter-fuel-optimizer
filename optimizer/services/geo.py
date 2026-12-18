"""Pure geometry helpers: haversine, polyline decoding, and matching points onto a route polyline."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

EARTH_RADIUS_MILES = 3958.7613
MILES_PER_DEG_LAT = EARTH_RADIUS_MILES * math.pi / 180.0
METERS_PER_MILE = 1609.344

LatLon = Tuple[float, float]


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def decode_polyline(encoded: str, precision: int = 5) -> List[LatLon]:
    """Decode a Google/OSRM/ORS encoded polyline into [(lat, lon), ...]."""
    factor = 10 ** precision
    coords: List[LatLon] = []
    index = lat = lon = 0
    while index < len(encoded):
        for axis in (0, 1):
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == 0:
                lat += delta
            else:
                lon += delta
        coords.append((lat / factor, lon / factor))
    return coords


def encode_polyline(coords: Sequence[LatLon], precision: int = 5) -> str:
    """Encoder (used by tests to build fixtures)."""
    factor = 10 ** precision
    out, plat, plon = [], 0, 0
    for lat, lon in coords:
        ilat, ilon = round(lat * factor), round(lon * factor)
        for delta in (ilat - plat, ilon - plon):
            v = ~(delta << 1) if delta < 0 else delta << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        plat, plon = ilat, ilon
    return "".join(out)


@dataclass(frozen=True)
class RouteMatch:
    distance_miles: float  # perpendicular distance from the route
    position_miles: float  # distance along the route from the start


class RouteIndex:
    """Spatial index over a route polyline for O(1)-ish "how far along / how far off the route is this point".

    Built once per request; every candidate station is then matched locally (no per-station API calls).
    ``total_miles`` may be supplied (e.g. the provider's driven distance); along-route positions are then scaled
    so the polyline length equals it.
    """

    CELL_DEG = 0.25

    def __init__(self, coords: Sequence[LatLon], tolerance_miles: float, total_miles: Optional[float] = None):
        if len(coords) < 2:
            raise ValueError("route needs at least 2 points")
        self.coords = list(coords)
        self.tolerance = float(tolerance_miles)
        cum = [0.0]
        for (a, b), (c, d) in zip(self.coords, self.coords[1:]):
            cum.append(cum[-1] + haversine_miles(a, b, c, d))
        self.polyline_miles = cum[-1]
        self.scale = (total_miles / self.polyline_miles) if (total_miles and self.polyline_miles > 0) else 1.0
        self.cum = cum
        self.total_miles = self.polyline_miles * self.scale
        self._grid: Dict[Tuple[int, int], List[int]] = defaultdict(list)
        self._build()

    @property
    def bbox(self) -> Tuple[float, float, float, float]:
        """(min_lat, max_lat, min_lon, max_lon) of the route expanded by the tolerance."""
        lats = [p[0] for p in self.coords]
        lons = [p[1] for p in self.coords]
        dlat = self.tolerance / MILES_PER_DEG_LAT
        dlon = self.tolerance / (MILES_PER_DEG_LAT * max(0.05, math.cos(math.radians(max(abs(min(lats)), abs(max(lats)))))))
        return min(lats) - dlat, max(lats) + dlat, min(lons) - dlon, max(lons) + dlon

    def _cell(self, lat: float, lon: float) -> Tuple[int, int]:
        return math.floor(lat / self.CELL_DEG), math.floor(lon / self.CELL_DEG)

    def _build(self) -> None:
        dlat = self.tolerance / MILES_PER_DEG_LAT
        for i, ((la1, lo1), (la2, lo2)) in enumerate(zip(self.coords, self.coords[1:])):
            coslat = max(0.05, math.cos(math.radians(max(abs(la1), abs(la2)))))
            dlon = self.tolerance / (MILES_PER_DEG_LAT * coslat)
            r0, c0 = self._cell(min(la1, la2) - dlat, min(lo1, lo2) - dlon)
            r1, c1 = self._cell(max(la1, la2) + dlat, max(lo1, lo2) + dlon)
            for r in range(r0, r1 + 1):
                for c in range(c0, c1 + 1):
                    self._grid[(r, c)].append(i)

    def match(self, lat: float, lon: float) -> Optional[RouteMatch]:
        """Nearest point on the route if within tolerance, else None."""
        best: Optional[Tuple[float, float]] = None
        coslat = math.cos(math.radians(lat))
        for i in self._grid.get(self._cell(lat, lon), ()):
            (la1, lo1), (la2, lo2) = self.coords[i], self.coords[i + 1]
            ax, ay = (lo1 - lon) * coslat * MILES_PER_DEG_LAT, (la1 - lat) * MILES_PER_DEG_LAT
            bx, by = (lo2 - lon) * coslat * MILES_PER_DEG_LAT, (la2 - lat) * MILES_PER_DEG_LAT
            dx, dy = bx - ax, by - ay
            seg2 = dx * dx + dy * dy
            t = 0.0 if seg2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / seg2))
            dist = math.hypot(ax + t * dx, ay + t * dy)
            pos = self.cum[i] + t * (self.cum[i + 1] - self.cum[i])
            if best is None or dist < best[0] - 1e-9 or (abs(dist - best[0]) <= 1e-9 and pos < best[1]):
                best = (dist, pos)
        if best is None or best[0] > self.tolerance:
            return None
        return RouteMatch(distance_miles=best[0], position_miles=best[1] * self.scale)
