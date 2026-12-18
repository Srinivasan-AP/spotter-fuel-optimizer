# Spotter Fuel-Route Optimizer

Django REST API for the Spotter *Backend Django Engineer* assessment. Given a US start and finish it returns the driving
route, the **cost-optimal fuel stops** for a vehicle with a **500-mile range, 10 MPG and a 50-gallon tank**, the **total fuel
cost**, and a **GeoJSON map** (route line + stops), using the supplied fuel-price CSV.

> **Verification status (read this first).** Everything is covered by automated tests that use **mocked routing responses and
> synthetic stations**. The two things that need real network access have **not** been exercised live by the author:
> (1) downloading the US Census Gazetteer (needed to give stations coordinates) and (2) calling a real OSRM server.
> See [What still needs real network access](#what-still-needs-real-network-access).

## Contents
[Features](#features) · [Architecture](#architecture) · [Install & run](#install--run) · [Configuration](#configuration) ·
[Data import](#data-import) · [API](#api) · [Algorithm](#the-optimisation-algorithm) · [Accuracy & assumptions](#accuracy-and-assumptions) ·
[Tests](#tests) · [Postman](#postman) · [Network checklist](#what-still-needs-real-network-access) · [Layout](#project-layout)

## Features
- `POST /api/v1/route/optimize/` - route, fuel stops, per-stop and total cost, GeoJSON map, call counters.
- **One routing call per request** (zero when the same start/finish was cached); **no per-station API calls** - stations are matched to the route polyline locally.
- Start/finish as `"lat,lon"`, `{lat, lon}` or `"City, ST"` (resolved from the local gazetteer table, no external geocoder). Free-text addresses via Nominatim are opt-in.
- Greedy optimiser **verified against an exact dynamic-programming reference**.
- Routing behind a provider interface (OSRM default, configurable endpoint).
- Uniform JSON error envelope, DRF throttling, idempotent import commands with import statistics.

## Architecture
```
client -> DRF view (validate) -> planner
            |- geocoding   "lat,lon" | "City, ST" (local Place table) | Nominatim (opt-in)
            |- routing     RoutingProvider (OSRM) --> ONE directions call, cached by start/finish
            |- geo         RouteIndex: grid index over the polyline; bbox DB query -> point-to-polyline match (local)
            |- fuel        pure optimiser (no Django, no I/O)
            `- response    route, fuel_stops, fuel, map (GeoJSON), notes, meta

offline:  CSV + Census Gazetteer --import_gazetteer / import_fuel_prices--> Place, Station tables (+ ImportRun stats)
```

## Install & run
Requires Python 3.12+ (developed on 3.13). Django 6.1, DRF 3.18.
```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py import_gazetteer --file 2024_Gaz_place_national.zip   # see "Data import"
python manage.py import_fuel_prices --csv data/fuel-prices-for-be-assessment.csv
python manage.py runserver                                             # http://localhost:8000
pytest                                                                 # run the test-suite
```
The API starts without the gazetteer, but then no station has coordinates, so any trip longer than 500 mi returns
`422 no_feasible_fuel_plan` with a hint to run the imports (stations are never guessed).

## Configuration
Settings read **real environment variables** (`.env.example` lists them; load with `set -a; source .env; set +a`).

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | insecure dev key | **Set in production** |
| `DJANGO_DEBUG` | `0` | `1` for debug |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | comma separated |
| `DB_NAME` (+`DB_USER`,`DB_PASSWORD`,`DB_HOST`,`DB_PORT`) | unset -> SQLite | set `DB_NAME` to use PostgreSQL (needs `pip install psycopg[binary]`) |
| `ROUTING_PROVIDER` | `optimizer.services.routing.OSRMProvider` | dotted path of a `RoutingProvider` subclass |
| `OSRM_BASE_URL` | `https://router.project-osrm.org` | point at your own OSRM for real traffic |
| `OSRM_PROFILE` / `OSRM_TIMEOUT_SECONDS` | `driving` / `20` | |
| `ROUTE_CACHE_SECONDS` | `86400` | route cache TTL (per-process locmem cache) |
| `CORRIDOR_MILES` | `10` | station search corridor; per-request override 1-50 |
| `GEOCODER` | `none` | `nominatim` enables free-text geocoding (respect its usage policy; set `NOMINATIM_USER_AGENT`) |
| `THROTTLE_ANON` | `60/min` | DRF anonymous throttle |

**OSRM public demo server:** `router.project-osrm.org` is a shared demo instance - no SLA, intended for light use, may
rate-limit (the API maps HTTP 429/5xx/timeouts to clean `502`/`504` errors). For anything beyond a demo, self-host OSRM
or set `OSRM_BASE_URL` to a hosted instance. (The exact demo-server terms were not verified from an authoritative page; check
them before relying on it - see `docs/PROVIDER_NOTES.md`.)

## Data import
The CSV has **no coordinates** (only highway/exit text, city, state). Coordinates come from the **US Census Gazetteer "Places"**
file (public domain, city-centroid internal points):
1. Download "Places" national file from <https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html> (zip or txt), or run `import_gazetteer --download` if the machine has network access.
2. `python manage.py import_gazetteer --file <path>`
3. `python manage.py import_fuel_prices` (idempotent - re-run any time, e.g. after loading the gazetteer).

Policies (all reported in the import stats JSON): exact duplicate rows removed after whitespace normalisation; **one station per OPIS ID with the
median price** of its distinct rows (597 IDs have conflicting prices; the CSV has no dates or grades); Canadian provinces excluded
(`non_us`); city not in gazetteer -> `unmatched_city`; same-name places > 15 mi apart -> `ambiguous_city`; none of these get coordinates.
Nearby same-name places resolve to the largest land area. Stats include located/excluded counts and a sample of unmatched cities.

Real CSV, gazetteer not loaded (verified): 8,151 rows -> 26 duplicates removed -> 6,738 stations (112 non-US, 6,626 awaiting coordinates).
**The located/unmatched split with the real gazetteer is unknown until you run the import** - expect some small truck-stop towns to miss;
improve `optimizer/text.py::city_key` if the unmatched sample shows a pattern.

## API
`POST /api/v1/route/optimize/`
```json
{"start": "Dallas, TX", "finish": {"lat": 41.8781, "lon": -87.6298}, "corridor_miles": 10, "include_geometry": true}
```
| Field | Notes |
|---|---|
| `start`, `finish` | `"lat,lon"`, `{lat, lon}` or `"City, ST"`; must be inside the continental US |
| `corridor_miles` | optional, 1-50 (default 10): max distance of a station from the route |
| `include_geometry` | optional, default true: include the route LineString in `map` |

Response (abridged; **this sample comes from mocked route data + synthetic stations**, see `postman/`):
```json
{
  "route": {"distance_miles": 1036.4, "duration_minutes": 1036.4, "provider": "fake",
            "start": {"label": "30.00000,-97.00000", "resolved_by": "coordinates"}, "finish": {"...": "..."}},
  "fuel_stops": [{"station_id": 1001, "name": "SYNTHETIC STOP 1001", "price_per_gallon": "3.500", "price_basis": "single_row",
                  "location_precision": "city_centroid_approximate", "miles_from_start": 414.6, "distance_from_route_miles": 0.0,
                  "gallons_purchased": "19.093", "cost": "66.83"}, "..."],
  "fuel": {"initial_tank_gallons": 50.0, "initial_tank_cost_excluded": true, "gallons_consumed": "103.640",
           "gallons_purchased": "53.640", "gallons_remaining_at_destination": "0.000", "total_cost": "170.47", "currency": "USD"},
  "map": {"type": "FeatureCollection", "features": ["route LineString", "start", "finish", "fuel_stop Points"]},
  "notes": ["The initial full 50-gallon tank is assumed free ...", "..."],
  "meta": {"external_routing_calls": 1, "route_served_from_cache": false, "external_geocoding_calls": 0,
           "stations_in_corridor": 3, "corridor_miles": 10.0}
}
```
`gallons_consumed` (distance / MPG) and `gallons_purchased` are reported separately: purchased = consumed - 50 initial + leftover.
`total_cost` is the sum of the per-stop costs (each rounded to cents). `GET /api/v1/health/` reports station counts by import status.

**Errors** - `{"error": {"code", "message", "details"}}`

| HTTP | code | When |
|---|---|---|
| 400 | `validation_error` / `bad_request` | missing/invalid fields, bad JSON, `corridor_miles` out of 1-50 |
| 415 / 405 | `unsupported_media_type` / `method_not_allowed` | non-JSON body / wrong verb |
| 422 | `location_unresolved` | text that is not `lat,lon` / `City, ST` and the geocoder is off or finds nothing |
| 422 | `outside_usa` | coordinates outside the continental-US box (checked before any routing call) |
| 422 | `no_route` | provider found no drivable route / point not near a road |
| 422 | `no_feasible_fuel_plan` | a gap > 500 mi between reachable stations; details give gap miles and a hint |
| 429 | `throttled` | rate limit |
| 502 / 504 | `routing_provider_error` / `routing_timeout` | provider unreachable, rate-limited, bad response / timed out |

## The optimisation algorithm
Model: stations at positions *x* (miles along the route) with prices *p*; tank = 500 mi of range; the tank **starts full and that fuel is
free**; fuel is divisible; no buying between stations; the destination is a price-0 terminal.

Greedy rule at each station: if a **strictly cheaper** station is reachable on a full tank, drive to the **nearest** such station buying only
the shortfall; otherwise **fill up** and drive to the **cheapest reachable** station (ties: the farthest, giving fewer stops). This is the
classic optimal solution to the gas-station problem. It runs in near-linear time on the corridor stations (O(n) per step window, n small).

**Verification:** `tests/reference_dp.py` is an independent exact DP over (station, integer fuel level) that shares no code with the greedy.
`tests/test_fuel_algorithm.py` asserts equal minimum cost (or both infeasible) on ~2,400 random instances (ties, duplicates, same-position
stations, unreachable gaps) plus a real 500 mi / 10 MPG scaling run, and checks fuel never goes negative or above the tank.

**Optimality is relative to the model's inputs.** It does *not* make the real-world cost optimal - see below.

## Accuracy and assumptions
- About 5% of US stations (unincorporated places, townships, ambiguous names) have no coordinates and are excluded, so the plan can only be slightly costlier than a full-coverage optimum.
- Station positions are **city centroids** (approximate, can be several miles off, more in big cities); the API labels them `city_centroid_approximate`.
- A station within the corridor is treated as on the route: **detour distance/time is not added** (`distance_from_route_miles` is reported).
- Prices are static CSV snapshots (median per station ID); no dates, grades or live prices.
- The initial full tank is free (excluded from `total_cost`, disclosed in every response and in `notes`); leftover fuel at the destination is not refunded.
- Fixed vehicle: 500 mi, 10 MPG, 50 gal. Continental US only (the dataset has no AK/HI).
- Provider distance is used as the route length; polyline positions are scaled to it.

## Tests
```bash
pytest                    # 110 passed, 2 skipped (opt-in live tests) - last run in the build environment
pytest tests/test_live_optional.py -rs     # see the skip reasons; enable with GAZETTEER_FILE / LIVE_OSRM=1
```
Coverage: optimiser vs DP, geometry/matching (incl. brute-force cross-check), both importers + commands, OSRM provider (mocked HTTP:
success, NoRoute, 429, 5xx, timeout, connection error), routing cache, Nominatim (mocked), throttling, API validation/error mapping,
GeoJSON output, corridor option, and a synthetic scale test (6,700 stations, 20,000-point route, ~0.4 s in the build environment;
the test's budget is a generous 10 s and the figure is a timing from one run, not a guarantee).

## Postman
`postman/spotter_fuel_optimizer.postman_collection.json` + `postman/spotter_local.postman_environment.json` (variable `baseUrl`).
Requests have Postman test scripts and saved example responses. **The saved examples were generated by running the real Django app on mocked
route data and synthetic stations** (regenerate with `python scripts/build_postman_collection.py`); the `City, ST` request has no saved
example because it needs the real gazetteer. Live responses will differ.

## Live verification log (run by the project author on their own machine, 2026-12-17; pasted output, not re-run by the assistant)
- Gazetteer imported; fuel CSV import: 6,738 stations -> **6,223 located**, 374 unmatched city, 29 ambiguous, 112 non-US (before the tiered-matching fix below).
- `pytest tests/test_live_optional.py` -> 2 passed (real-gazetteer match-rate test and live OSRM route test).
- Live `Dallas, TX -> Chicago, IL` (both resolved from the gazetteer, real OSRM): 963.23 mi, 1026.9 min, 96.323 gal consumed, 46.323 purchased, 4 stops, total **$135.05**, `external_routing_calls: 1`, 188 stations in corridor. Arithmetic re-checked by hand: stop gallons and costs sum to the totals; stop order follows the greedy rule.
- Final import after the Pecos fix (author-reported): **6,300 located (95.1% of 6,626 US stations)**, 295 unmatched, 31 ambiguous, 112 non-US; Pecos, TX matches.
- Cache (author-reported, same Dallas -> Chicago request twice): 1st `external_routing_calls: 1, route_served_from_cache: false`; 2nd `0` / `true`; 188 stations in corridor both times.
- Sparse route (author-reported) El Paso, TX -> Dallas, TX: 640.42 mi, one stop (Roscoe, TX, mile 406.7, 14.042 gal @ $2.759 = $38.74); legs 406.7 and 233.7 mi. Arithmetic re-checked by hand.
- Live validation error (author-reported): finish at 51.5,-0.12 -> `outside_usa`.
- Geometry (author-reported): `map` has 1 route, 1 start, 1 finish and 4 fuel_stop features for Dallas -> Chicago; route has 9,655 coordinates, first = (-96.766417, 32.793249).
- Postman collection run against the live local server, `Spotter local` environment (author-reported): **28 tests passed, 0 failed, 0 errors**.
- Visual check (author-reported): `map.geojson` for Dallas -> Chicago opened in geojson.io; the route runs Dallas to Chicago and the four fuel-stop markers sit along it.
- Real-data finding: the unmatched list was dominated by large cities (Boise, Nashville, Augusta, Macon, Lexington, Carson City, Pecos) because of gazetteer naming quirks. Fixed by tiered name matching (`optimizer/places.py`, tests in `tests/test_place_matching.py`, mock gazetteer rows modelled on the observed names). After the tiered fix (author-reported): **6,291 located (94.9% of 6,626 US stations)**, 304 unmatched, 31 ambiguous, 112 non-US. `python manage.py explain_unmatched` lists what is still unmatched and similar gazetteer names.

- Diagnosis of the remaining misses (from the author's `explain_unmatched` output and a search of the Places file): one more real bug, **'Town of Pecos city'** (TX; fixed with a leading 'Town/City/Village of' strip, regression test added; new count not yet measured, expect ~+9). Everything else is absent from the Census *Places* file (townships such as Mahwah/North Brunswick/Montague NJ, and unincorporated places such as Ruther Glen, Raphine, Waddy, Colfax NC, Jean NV, St. Johns FL) or genuinely ambiguous (Marion/Middletown/Midway/Jonestown/Middlebury). These stay excluded by design (never guessed); a County Subdivisions gazetteer fallback could recover the township cases but is not implemented.

## What still needs real network access
| Item | Why it is unverified | How to verify |
|---|---|---|
| Census Gazetteer download / real station coordinates | build sandbox blocked census.gov (author's own run: see log above) | `import_gazetteer --download` (or manual file), then `import_fuel_prices`; read the stats |
| Live OSRM call and response parsing | build sandbox blocked router.project-osrm.org; parsing is tested only against the documented response shape via mocked HTTP | `LIVE_OSRM=1 pytest tests/test_live_optional.py` or `python scripts/smoke_live.py "Dallas, TX" "Chicago, IL"` |
| Real end-to-end result and real-gazetteer match rate | depends on both items above | `GAZETTEER_FILE=... pytest tests/test_live_optional.py`, then the Postman requests |
| Nominatim (optional) | mocked only | set `GEOCODER=nominatim` and send a free-text address |

## Project layout
```
config/                settings (env-driven), urls
optimizer/models.py    Place, Station, ImportRun
optimizer/importers.py gazetteer + fuel CSV pipelines;  management/commands/import_gazetteer|import_fuel_prices
optimizer/services/    fuel.py (optimiser) geo.py (matching) routing.py geocoding.py planner.py
optimizer/views.py serializers.py exceptions.py urls.py text.py places.py
tests/                 110 tests; fakes.py (mock route provider), reference_dp.py (exact DP)
postman/  scripts/  docs/  data/fuel-prices-for-be-assessment.csv
PROGRESS.md  PORTABLE_HANDOFF.md
```
