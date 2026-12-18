# PORTABLE HANDOFF (after Milestones 1-7)

Task: Spotter Backend Django Engineer assessment - `POST /api/v1/route/optimize/` returns route + optimal fuel stops + total cost + GeoJSON map.
Fixed: range 500 mi, 10 MPG, 50 gal tank, USA, free routing API, latest stable Django + DRF, pytest, external calls mocked in tests.
Deliverables: GitHub-ready repo (this), Postman collection (`postman/`), Loom script (`docs/LOOM_SCRIPT.md`; the video itself must be recorded by the user).

## Decisions (final)
Median price per OPIS ID after removing exact duplicates | initial full tank free & excluded from cost (disclosed in response + README; consumed vs purchased reported separately) |
Census Gazetteer city centroids = approximate coordinates (labelled `city_centroid_approximate`); unmatched/ambiguous/Canadian excluded + counted, never invented; import is re-runnable |
OSRM default behind `RoutingProvider`, configurable endpoint | greedy verified against exact DP | corridor default 10 mi, per-request 1-50.

## State
Complete, runnable, tested: `pip install -r requirements.txt && python manage.py migrate && pytest` -> **110 passed, 2 skipped** (Python 3.13, Django 6.1.4, DRF 3.18.3, httpx 0.29, pytest 9.2, pytest-django 4.14). Also verified by unzipping the final ZIP into a fresh venv.
**Not verified (network blocked in the build sandbox):** real Census Gazetteer download/match rate (real CSV imports as 6,626 `no_gazetteer` + 112 `non_us` stations until it is loaded);
live OSRM call - provider logic is tested ONLY with mocked HTTP against the documented OSRM `/route/v1` GeoJSON response; Nominatim (mocked only). Postman saved examples are from MOCKED route + SYNTHETIC stations.
Do not claim live integration works until the commands in README "What still needs real network access" have been run.

## Layout
config/ | optimizer/{models,importers,text,views,serializers,exceptions,urls}.py | optimizer/services/{fuel,geo,routing,geocoding,planner}.py | optimizer/management/commands/{import_gazetteer,import_fuel_prices}.py |
tests/ (fakes.py mock provider, reference_dp.py exact DP, test_*.py, test_live_optional.py opt-in) | postman/ | scripts/{inspect_csv,build_postman_collection,smoke_live}.py | docs/ | data/fuel-prices-for-be-assessment.csv

## Live verification (author-reported, pasted output; not re-run by the assistant)
Gazetteer loaded; CSV import: 6,223 located / 374 unmatched / 29 ambiguous / 112 non-US (pre-fix). Live Dallas->Chicago via real OSRM: 963.23 mi, $135.05, 4 stops, 1 routing call. 2 live opt-in tests passed.
Bug fixed afterwards: big cities unmatched due to gazetteer names ('Boise City city', 'Nashville-Davidson ... (balance)', 'Carson City', 'Mc Calla'); tiered matching in optimizer/places.py (used by importer and 'City, ST' geocoding). Author re-import after tiering: 6,291 located / 304 unmatched / 31 ambiguous. Then 'Town of Pecos city' prefix fixed (new count unmeasured, expect ~+9; re-run import). Remaining misses are absent from the Census Places file (NJ townships, unincorporated places) or ambiguous - deliberately excluded; optional future fallback: County Subdivisions gazetteer.
Observation (not a bug): the optimiser can make tiny purchases (e.g. 1.17 gal 11.7 mi after a fill) to save cents; optional future `min_stop_gallons` setting.

Later live checks (author-reported, 2026-12-18): 6,300 located after Pecos fix; repeat Dallas->Chicago served from cache (0 external calls); El Paso->Dallas: 640.42 mi, 1 stop (Roscoe TX), $38.74; `outside_usa` validation; map features route/start/finish + 4 stops. Postman collection run on live server: 28 passed, 0 failed (author-reported). geojson.io visual check done (author-reported). Pending: GitHub push, Loom.

## Behaviours worth knowing
One routing call per request; cache key = provider + start/finish rounded to 4 dp (~10 m), locmem (per-process) TTL `ROUTE_CACHE_SECONDS`; failures never cached.
Stations: bbox DB filter on lat/lon then grid-indexed point-to-polyline match; positions scaled to provider distance. Infeasible gap -> 422 `no_feasible_fuel_plan`.
Error envelope `{"error": {code, message, details}}` incl. DRF 400/405/415/429. Total cost = sum of per-stop costs rounded to cents. DEBUG defaults to off.

## Next steps (for a human or another AI)
1. With network: load gazetteer, run imports, inspect `unmatched_city_sample`, improve `optimizer/text.py::city_key` if needed (add tests).
2. Run the live checks; only then update README/PROGRESS to say they were verified.
3. Record the Loom (script ready), push to GitHub. If the API changes, regenerate the Postman collection with `scripts/build_postman_collection.py`.
Possible extensions (not done): production cache (Redis) for multi-process route caching, detour-aware cost, HTML map view.
