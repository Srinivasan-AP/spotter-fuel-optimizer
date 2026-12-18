"""Import pipelines. Logic lives here (not in the management commands) so it is unit-testable.

Never fabricates data: a station whose city cannot be matched to the gazetteer keeps latitude/longitude = NULL,
is flagged (status != ok) and is excluded from route matching; counts are reported in the import stats.
"""
from __future__ import annotations

import csv
import io
import statistics
import zipfile
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Dict, Iterable, List

from django.db import transaction

from .models import ImportRun, Place, Station
from .places import build_index, lookup
from .services.geo import haversine_miles
from .text import city_key, squash_ws

CANADIAN_PROVINCES = {"ON", "AB", "BC", "MB", "SK", "QC", "NS", "NB", "YT", "NL", "PE", "NT", "NU"}
PRICE_Q = Decimal("0.000001")


def read_gazetteer_text(path: str) -> str:
    """Read a Census gazetteer places file (.txt, or the official .zip containing it)."""
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as zf:
            name = next(n for n in zf.namelist() if n.lower().endswith(".txt"))
            return zf.read(name).decode("utf-8-sig", errors="replace")
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        return fh.read()


def import_gazetteer(text: str) -> Dict:
    """Parse the tab-separated Census gazetteer 'places' file and (re)load the Place table."""
    reader = csv.reader(io.StringIO(text), delimiter="\t")
    header = [h.strip().upper() for h in next(reader)]
    col = {h: i for i, h in enumerate(header)}
    for needed in ("USPS", "GEOID", "NAME", "INTPTLAT", "INTPTLONG"):
        if needed not in col:
            raise ValueError(f"Gazetteer file missing column {needed}; found {header}")
    land_i = col.get("ALAND_SQMI")
    places: List[Place] = []
    skipped = 0
    for row in reader:
        if not row or len(row) < len(header) - 1:
            continue
        try:
            lat, lon = float(row[col["INTPTLAT"]]), float(row[col["INTPTLONG"]])
        except ValueError:
            skipped += 1
            continue
        name = squash_ws(row[col["NAME"]])
        places.append(
            Place(
                geoid=row[col["GEOID"]].strip(),
                state=row[col["USPS"]].strip().upper(),
                name=name,
                name_key=city_key(name, strip_suffix=True),
                latitude=lat,
                longitude=lon,
                land_sq_mi=float(row[land_i]) if land_i is not None and row[land_i].strip() else 0.0,
            )
        )
    with transaction.atomic():
        Place.objects.all().delete()
        Place.objects.bulk_create(places, batch_size=2000)
    stats = {"places_loaded": len(places), "rows_skipped_bad_coordinates": skipped}
    ImportRun.objects.create(kind="gazetteer", stats=stats)
    return stats


def parse_fuel_csv(text: str):
    """Yield normalised dict rows (whitespace stripped/collapsed); raises on missing columns."""
    reader = csv.DictReader(io.StringIO(text))
    required = ["OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State", "Rack ID", "Retail Price"]
    missing = [c for c in required if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"CSV missing columns: {missing}")
    for r in reader:
        yield {
            "opis_id": int(r["OPIS Truckstop ID"]),
            "name": squash_ws(r["Truckstop Name"]),
            "address": squash_ws(r["Address"]),
            "city": squash_ws(r["City"]),
            "state": squash_ws(r["State"]).upper(),
            "rack_id": int(r["Rack ID"]),
            "price": Decimal(r["Retail Price"].strip()),
        }


def _median(values: List[Decimal]) -> Decimal:
    return Decimal(str(statistics.median(values))).quantize(PRICE_Q)


def _locate(state: str, city: str, index: Dict, ambiguity_miles: float):
    """Return (status, lat, lon) for a US city/state using the gazetteer index."""
    cands = lookup(index, state, city)
    if not cands:
        return Station.Status.UNMATCHED, None, None
    best = max(cands, key=lambda p: p.land_sq_mi)
    for p in cands:
        if haversine_miles(best.latitude, best.longitude, p.latitude, p.longitude) > ambiguity_miles:
            return Station.Status.AMBIGUOUS, None, None
    return Station.Status.OK, best.latitude, best.longitude


def import_fuel_prices(text: str, ambiguity_miles: float = 15.0) -> Dict:
    """Load stations: dedupe exact rows, one station per OPIS ID, median price, join to gazetteer centroids."""
    rows = list(parse_fuel_csv(text))
    unique = list(dict.fromkeys(tuple(sorted(r.items())) for r in rows))
    unique = [dict(t) for t in unique]
    by_id: Dict[int, List[dict]] = defaultdict(list)
    for r in unique:
        by_id[r["opis_id"]].append(r)

    index = build_index(Place.objects.all())
    gazetteer_loaded = Place.objects.exists()

    stats = Counter()
    unmatched_cities: Counter = Counter()
    stations: List[Station] = []
    for opis_id, group in by_id.items():
        prices = [g["price"] for g in group]
        name = Counter(g["name"] for g in group).most_common(1)[0][0]
        first = group[0]
        state, city = first["state"], first["city"]
        if state in CANADIAN_PROVINCES:
            status, lat, lon = Station.Status.NON_US, None, None
        elif not gazetteer_loaded:
            status, lat, lon = Station.Status.NO_GAZETTEER, None, None
        else:
            status, lat, lon = _locate(state, city, index, ambiguity_miles)
        if status in (Station.Status.UNMATCHED, Station.Status.AMBIGUOUS):
            unmatched_cities[f"{city}, {state}"] += 1
        stats[f"status_{status}"] += 1
        if len(set(prices)) > 1:
            stats["stations_with_conflicting_prices"] += 1
        stations.append(
            Station(
                opis_id=opis_id,
                name=name,
                address=first["address"],
                city=city,
                state=state,
                rack_id=first["rack_id"],
                price=_median(prices),
                price_min=min(prices).quantize(PRICE_Q),
                price_max=max(prices).quantize(PRICE_Q),
                price_rows=len(set(prices)),
                latitude=lat,
                longitude=lon,
                geo_precision="city_centroid" if status == Station.Status.OK else "none",
                status=status,
            )
        )
    with transaction.atomic():
        Station.objects.all().delete()
        Station.objects.bulk_create(stations, batch_size=2000)

    out = {
        "csv_rows_read": len(rows),
        "exact_duplicate_rows_removed": len(rows) - len(unique),
        "unique_stations": len(stations),
        "price_policy": "median of distinct de-duplicated rows per OPIS ID",
        "stations_with_conflicting_prices": stats["stations_with_conflicting_prices"],
        "gazetteer_loaded": gazetteer_loaded,
        "located_city_centroid": stats[f"status_{Station.Status.OK}"],
        "excluded_non_us": stats[f"status_{Station.Status.NON_US}"],
        "excluded_unmatched_city": stats[f"status_{Station.Status.UNMATCHED}"],
        "excluded_ambiguous_city": stats[f"status_{Station.Status.AMBIGUOUS}"],
        "excluded_no_gazetteer": stats[f"status_{Station.Status.NO_GAZETTEER}"],
        "unmatched_city_sample": unmatched_cities.most_common(15),
    }
    out["usable_for_routing"] = out["located_city_centroid"]
    ImportRun.objects.create(kind="fuel_prices", stats=out)
    return out
