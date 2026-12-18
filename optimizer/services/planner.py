"""Orchestration: locations -> ONE route call -> local corridor matching -> fuel plan -> response dict."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from django.conf import settings

from ..exceptions import NoFeasiblePlanError
from ..models import Station
from .fuel import Candidate, InfeasibleRoute, plan_fuel_stops
from .geocoding import resolve_location
from .geo import RouteIndex
from .routing import get_route

CENT = Decimal("0.01")
GAL = Decimal("0.001")


def _money(x: float) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


def corridor_candidates(index: RouteIndex):
    """Stations with coordinates inside the route bbox, then precisely matched to the polyline (local, no API)."""
    min_lat, max_lat, min_lon, max_lon = index.bbox
    qs = Station.objects.filter(
        status=Station.Status.OK, latitude__gte=min_lat, latitude__lte=max_lat, longitude__gte=min_lon, longitude__lte=max_lon
    )
    out = []
    for st in qs.iterator():
        m = index.match(st.latitude, st.longitude)
        if m is not None:
            out.append((st, m))
    return out


def plan_trip(start_in, finish_in, corridor_miles: Optional[float] = None, include_geometry: bool = True,
              provider=None, geocoder=None) -> dict:
    fuel_cfg = settings.FUEL
    corridor = float(corridor_miles if corridor_miles is not None else settings.CORRIDOR_MILES)

    start = resolve_location(start_in, "start", geocoder)
    finish = resolve_location(finish_in, "finish", geocoder)
    geocode_calls = sum(1 for loc in (start, finish) if loc.source == "nominatim")

    route, cached = get_route((start.lat, start.lon), (finish.lat, finish.lon), provider)
    index = RouteIndex(route.coords, corridor, total_miles=route.distance_miles)
    matches = corridor_candidates(index)
    by_id = {st.opis_id: (st, m) for st, m in matches}
    candidates = [Candidate(st.opis_id, m.position_miles, float(st.price)) for st, m in matches]

    try:
        plan = plan_fuel_stops(index.total_miles, candidates, fuel_cfg["RANGE_MILES"], fuel_cfg["MPG"])
    except InfeasibleRoute as exc:
        hint = "Increase corridor_miles (max %g) to admit more stations." % settings.CORRIDOR_MILES_BOUNDS[1]
        if not Station.objects.filter(status=Station.Status.OK).exists():
            hint = "No located stations in the database: run `import_gazetteer` then `import_fuel_prices`."
        raise NoFeasiblePlanError(
            str(exc),
            {"gap_start_mile": round(exc.from_miles, 1), "gap_end_mile": round(exc.to_miles, 1),
             "range_miles": exc.range_miles, "stations_in_corridor": len(candidates),
             "corridor_miles": corridor, "hint": hint},
        )

    stops, total = [], Decimal("0.00")
    for s in plan.stops:
        st, m = by_id[s.candidate.key]
        cost = _money(s.cost)
        total += cost
        stops.append({
            "station_id": st.opis_id, "name": st.name, "address": st.address, "city": st.city, "state": st.state,
            "latitude": st.latitude, "longitude": st.longitude,
            "location_precision": "city_centroid_approximate",
            "price_per_gallon": str(st.price.quantize(Decimal("0.001"))),
            "price_basis": "median" if st.price_rows > 1 else "single_row",
            "miles_from_start": round(m.position_miles, 1),
            "distance_from_route_miles": round(m.distance_miles, 2),
            "gallons_purchased": str(Decimal(str(s.gallons)).quantize(GAL)),
            "fuel_on_arrival_gallons": str(Decimal(str(s.fuel_before_gallons)).quantize(GAL)),
            "fuel_after_fill_gallons": str(Decimal(str(s.fuel_after_gallons)).quantize(GAL)),
            "cost": str(cost),
        })

    def pt(loc, kind):
        return {"type": "Feature", "properties": {"kind": kind, "label": loc.label},
                "geometry": {"type": "Point", "coordinates": [loc.lon, loc.lat]}}

    features = [pt(start, "start"), pt(finish, "finish")]
    if include_geometry:
        features.insert(0, {"type": "Feature", "properties": {"kind": "route"},
                            "geometry": {"type": "LineString", "coordinates": [[lo, la] for la, lo in route.coords]}})
    for i, stop in enumerate(stops, 1):
        features.append({"type": "Feature",
                         "properties": {"kind": "fuel_stop", "order": i, "name": stop["name"], "cost": stop["cost"],
                                        "price_per_gallon": stop["price_per_gallon"],
                                        "location_precision": stop["location_precision"]},
                         "geometry": {"type": "Point", "coordinates": [stop["longitude"], stop["latitude"]]}})

    return {
        "route": {
            "start": {"label": start.label, "latitude": start.lat, "longitude": start.lon, "resolved_by": start.source},
            "finish": {"label": finish.label, "latitude": finish.lat, "longitude": finish.lon, "resolved_by": finish.source},
            "distance_miles": round(index.total_miles, 2),
            "duration_minutes": round(route.duration_minutes, 1),
            "provider": route.provider,
        },
        "fuel_stops": stops,
        "fuel": {
            "vehicle": {"range_miles": fuel_cfg["RANGE_MILES"], "mpg": fuel_cfg["MPG"], "tank_gallons": fuel_cfg["TANK_GALLONS"]},
            "initial_tank_gallons": round(plan.initial_gallons, 3),
            "initial_tank_cost_excluded": True,
            "gallons_consumed": str(Decimal(str(plan.gallons_consumed)).quantize(GAL)),
            "gallons_purchased": str(Decimal(str(plan.gallons_purchased)).quantize(GAL)),
            "gallons_remaining_at_destination": str(Decimal(str(plan.ending_gallons)).quantize(GAL)),
            "total_cost": str(total),
            "currency": "USD",
        },
        "map": {"type": "FeatureCollection", "features": features},
        "notes": [
            "The initial full 50-gallon tank is assumed free: total_cost covers only fuel purchased at the listed stops.",
            "Station coordinates are US Census city centroids (approximate), not exact station locations; stops are matched "
            f"to the route within a {corridor:g}-mile corridor and detours are not added to the route.",
            "Prices are the median of the CSV's distinct price rows per station; the CSV has no dates or fuel grades.",
            "The plan is cost-optimal for these inputs (verified against an exact DP in tests); real-world cost depends on "
            "live prices and true station locations.",
        ],
        "meta": {
            "external_routing_calls": 0 if cached else 1,
            "route_served_from_cache": cached,
            "external_geocoding_calls": geocode_calls,
            "stations_in_corridor": len(candidates),
            "corridor_miles": corridor,
        },
    }
