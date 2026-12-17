# Spotter Fuel Route Optimizer

A from-scratch Django REST API assessment project. It returns a US driving route and a cost-minimizing set of fuel purchases for a vehicle with a 50-gallon tank, 10 MPG, and a 500-mile full-tank range.

## Current status

The original assessment CSV and official 2026 Census Gazetteer Places file are included under `data/`. CSV profiling, the real median-price station import, and the independent fuel optimizer tests have run. An OpenRouteService (HeiGIT) API key is required for live route requests. No station coordinates are fabricated and no provider calls are made during CSV import.

## Data decisions

- Exact duplicate CSV records are removed after whitespace trimming.
- Repeated station IDs collapse to one record using the median of the supplied prices. The source has no fuel-grade or timestamp column, so a median is a neutral aggregation, not a current price.
- Canadian province rows are excluded. Rows whose US city/state cannot be uniquely matched to a Census Gazetteer place are skipped and counted. With the included 2026 file, 6,120 stations imported and 506 US station IDs were skipped as unmatched or ambiguous.
- Station and city inputs use Census Gazetteer 2026 Places internal-point coordinates. These represent the place, not the actual truckstop; they can be several miles from a real station.
- City/state endpoints are locally resolved against the same gazetteer. Coordinate endpoints are accepted within a broad coverage bounding box; this is a coarse check and does not prove a point lies inside a US boundary.
- Route candidate stops are the stations whose Gazetteer point is within 15 miles of the route polyline (configurable). We project each point to the route locally. There is no per-station route or geocoding call, so actual station access detours are not measured. Corridor false positives and omissions are possible.
- The initial 50 gallons are assumed available and already paid for. Their cost is excluded. `fuel_consumed_gallons`, `fuel_purchased_gallons`, and purchase `total_cost_usd` are reported separately.
- Fuel optimization uses dynamic programming over a conservative one-mile grid. Projected stop positions round forward to the next mile and route length rounds up. Its monetary optimum is exact on that grid; it is an estimate against centroid locations and does not model road detours.

## Routing provider research (checked 17 Dec 2026)

The comparison with GraphHopper and the public OSRM demo, including their free-plan restrictions, is in [docs/ROUTING_RESEARCH.md](docs/ROUTING_RESEARCH.md).

Selected: hosted openrouteservice Directions v2 (`driving-car`) on HeiGIT's current host, `api.heigit.org`. The integration uses the current path `/openrouteservice/v2/directions/driving-car/geojson`, sends one route request per optimization API call (there is no route cache), and receives a GeoJSON LineString, distance, duration, and attribution. The application makes no routing calls for individual fuel stops.

A free Standard key is available. The current published Standard allowance is 2,000 Directions requests per rolling 24-hour window and 40 requests per sliding 60-second window. The provider may reject excess traffic; respect the response quota headers and current account limits. The old `api.openrouteservice.org` hostname was removed on 24 Nov 2026, so this project uses `api.heigit.org`. The free-service Terms require attribution; responses include `© openrouteservice.org by HeiGIT | Map data © OpenStreetMap contributors`. Provider output carries its own license terms (the hosted Terms page currently says CC-BY 4.0); review the live Terms before redistributing or commercializing results. Routing data is OSM-derived and provider disclaims accuracy guarantees.

Sources: [HeiGIT API plans](https://openrouteservice.org/plans/), [API restrictions](https://openrouteservice.org/restrictions/), [current host migration notice](https://ask.openrouteservice.org/t/url-api-openrouteservice-org-removed/8189), [Directions v2 request and GeoJSON response docs](https://giscience.github.io/openrouteservice/api-reference/endpoints/directions/requests-and-return-types), [Terms of Service](https://openrouteservice.org/terms-of-service/). The quotas and service URL can change; recheck before deployment.

## Requirements and setup

Pinned framework versions: Django 6.1.4 and Django REST framework 3.18.3.

- Python 3.12+ (Django 6.1 supports Python 3.12–3.15).
- A HeiGIT API key with Directions access.
- Internet access for live routing calls. The Census Gazetteer file is bundled; the download helper can refresh it.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Set ORS_API_KEY in .env
python scripts/download_gazetteer.py  # optional: refresh the included Census file
python manage.py migrate
python manage.py import_fuel_prices data/fuel-prices-for-be-assessment.csv --gazetteer data/gazetteer_2026_places.txt
python scripts/verify_import.py
python manage.py test
python manage.py runserver
```

The official Census Gazetteer Places text file is included in `data/` for a fully offline import. It is also downloadable directly from [2026 Gazetteer Places](https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_place_national.zip). Its pipe-delimited rows have `NAME`, `USPS`, `INTPTLAT`, and `INTPTLONG`; Census `NAME` includes the place type and the import removes the recognized trailing LSAD label for matching. The Gazetteer is a small static import, not a per-request service.

## Endpoint

`POST /api/v1/route/optimize/`

City/state body:

```json
{
  "start": {"city": "Austin", "state": "TX"},
  "end": {"city": "Dallas", "state": "TX"}
}
```

Or use `{"latitude": 30.2672, "longitude": -97.7431}` for each endpoint. City/state lookups must resolve uniquely in imported Census Places.

Response includes route GeoJSON, distance/duration, fuel stops, price, gallons purchased, total fuel cost, fuel consumed, and data-quality/assumption disclosures. Invalid input returns 400; routing-provider errors return 502; routes lacking a reachable station when more than 500 miles return 422.

## Tests

`tests/test_optimizer.py` compares the production dynamic program with an independently written exhaustive reference optimizer on deterministic cases and 60 seeded random cases. The 9-test suite mocks external routing, so test runs need no API key or network. The current environment run passed all 9 tests. A live provider request still requires a configured key. Run `python manage.py test` after installing dependencies.

## Project contents

- `optimizer/`: API, models, geospatial route projection, optimizer, Census/fuel importer.
- `data/fuel-prices-for-be-assessment.csv`: source CSV supplied for the assessment.
- `scripts/inspect_csv.py`: reproducible source profile.
- `scripts/download_gazetteer.py`: retrieves official Census Places file.
- `postman/Spotter-Fuel-Optimizer.postman_collection.json`: request sample.
- `docs/CSV_ANALYSIS.md`: source findings; `docs/ARCHITECTURE.md`: design.
- `LOOM_DEMO_SCRIPT.md`: walkthrough outline.
- `PORTABLE_HANDOFF.md` and `PROGRESS.md`: portable state/checkpoint.
