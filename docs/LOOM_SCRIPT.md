# Loom demo script (target 4:15, hard limit 5:00)

Spoken text is ~590 words (about 4:10 at a normal pace). Times are cumulative. **Rehearse once and trim if you run over.**

## Before recording (checklist, 3 minutes)
- [ ] `pip install -r requirements.txt`, `python manage.py migrate`, run both imports (gazetteer first) so stations have coordinates.
- [ ] `python manage.py runserver` in one terminal; Postman open with the collection + environment imported; editor open on `optimizer/services/fuel.py`.
- [ ] Run `pytest` once so you know the real numbers (build-environment result: **110 passed, 2 skipped**).
- [ ] Run `python scripts/smoke_live.py "Dallas, TX" "Chicago, IL"` once. **Only say the demo is "live" if that actually worked on your machine.** If OSRM or the gazetteer is unavailable, use the "mocked" lines marked *(fallback)*.

## 0:00 - 0:30 Intro (screen: README top)
"Hi, this is my submission for the Spotter backend Django assessment: an API that takes a US start and finish and returns the driving route, the cheapest fuel stops for a 500-mile-range, 10-MPG, 50-gallon vehicle, the total fuel cost, and a map as GeoJSON. It's Django and DRF, SQLite or Postgres, OSRM for routing, and pytest. I'll show the API in Postman, the architecture, the algorithm, and the test results."

## 0:30 - 1:30 Postman demo (screen: Postman)
"Here's the Postman collection. The request body takes start and finish as lat/lon, or as city and state, which is resolved from a local Census table, so no geocoding call is needed."
*(Live, only if verified)* "I'll send Dallas to Chicago." Click Send. "One call to OSRM, then everything else is local. The response has the route distance, the fuel stops in order with the price, gallons and cost at each, the total cost, and a GeoJSON map."
*(Fallback)* "I'm running this against mocked route data and synthetic stations, because live OSRM and the gazetteer weren't reachable when I built this. The response shape and the optimiser behaviour are real; the prices and geography are not."
Point at: `fuel.total_cost`, `initial_tank_cost_excluded: true`, `gallons_consumed` vs `gallons_purchased`, `meta.external_routing_calls: 1`.
"Send it again: `route_served_from_cache` is true, zero external calls. Now an error: a finish in London returns a clean 422, outside the USA, before any routing call. The Postman tests on each request check status, the cost sum and the 500-mile legs."

## 1:30 - 2:30 Architecture (screen: README diagram, then file tree)
"The view validates input, then a planner orchestrates. Locations come from lat/lon or the local gazetteer table. Routing goes through a provider interface; OSRM is the default and the endpoint is configurable. We make one directions call and cache it by start and finish. The route polyline goes into a grid index, so each candidate station is matched to the route locally, within a configurable corridor. There are no per-station API calls. The optimiser is a pure function with no Django and no I/O."
"The CSV has no coordinates, so stations get Census city-centroid coordinates, labelled approximate. Unmatched, ambiguous and Canadian stations are excluded and counted in the import stats; nothing is invented. Prices are the median per station ID after removing exact duplicates."

## 2:30 - 3:30 Algorithm (screen: `fuel.py`, then `tests/reference_dp.py`)
"The tank starts full and that fuel is free, so the cost covers only fuel bought, and the response says so. At each station: if a strictly cheaper station is reachable on a full tank, go to the nearest one and buy only what you need to get there. Otherwise fill up and go to the cheapest reachable station. The destination counts as a price-zero stop."
"I don't just trust that rule. This independent dynamic-programming reference computes the true minimum cost, and the tests compare it with the greedy result on about 2,400 random instances, including ties and impossible gaps. If a gap exceeds 500 miles, the API returns a 422 with the gap and a hint."
"One honest caveat: this proves optimality for the model. Real-world cost still depends on centroid positions, static prices and ignored detours, and the response notes say that."

## 3:30 - 4:15 Tests and wrap-up (screen: terminal)
Run `pytest`. "110 tests pass, and two opt-in live tests are skipped. They cover the optimiser against the DP, the geometry matcher against brute force, the importers, mocked OSRM failures like rate limiting and timeouts, caching, throttling, mocked Nominatim, error handling, and a synthetic scale test with 6,700 stations and a 20,000-point route."
"What I have not verified is live: the real gazetteer match rate and a real OSRM call. They are in the README checklist with the commands to run them. Thanks for watching."

## If you are running long, cut
The Nominatim and throttling mention, the file-tree walk, and the second Postman send (keep the cache sentence).
