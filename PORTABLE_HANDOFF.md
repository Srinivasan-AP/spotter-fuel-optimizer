# Portable handoff

## Objective
Independent from-scratch Django REST API for the Spotter Backend assessment. User supplied the original CSV at `C:\Users\srini\Downloads\fuel-prices-for-be-assessment.csv`; a copy is in `data/`.

## Decisions
- Exclude Canada, trim whitespace, remove exact normalized rows, median repeated prices per station ID.
- Census Gazetteer 2026 Places internal points for approximate city/station positions; no coordinate fabrication; unresolved/nonunique matches are skipped and counted.
- Full tank at departure, 50 gallons; initial fill cost excluded. Consumption 10 MPG; tank range 500 miles.
- HeiGIT hosted OpenRouteService Directions V2, current `api.heigit.org/openrouteservice` route root, one route request per API call. The free Standard plan page lists 2,000 Directions / 24h and 40/minute; attribution and terms are documented in README.
- 15-mile route corridor; actual station location/detour uncertain. Route is driving-car, not truck-specific.

## Current implementation
Django 6.1.4 + DRF 3.18.3 source, models, migrations, request validation, API endpoint, routing client, polyline matching, optimizer, median/duplicate/Canada import command, Census download helper, source profiler, tests, Postman, README, Loom script.

## Validation state
- Direct CSV profile completed: 8,151 rows, 26 exact normalized duplicates, 6,738 unique IDs, 677 repeated IDs after dedup, 597 repeated IDs with price variation, 620 Canadian rows, 3,808 US city/state pairs.
- Full `python manage.py test -v 2`: 9 tests passed, including API tests, provider request mock, Census parser, and dynamic-program comparison against exhaustive reference cases.
- Installed Django 6.1.4 and DRF 3.18.3 after testing the 3.17.0/Django 6.1 combination and finding a removed-symbol import error; 3.18.3 contains the Django 6.1 compatibility fix. Full test results are in PROGRESS.md.
- Census 2026 Places data is included in `data/gazetteer_2026_places.txt`. Import result: 6,120 stations loaded; 506 unmatched/ambiguous station IDs skipped; 26 exact duplicates removed; 620 Canada rows excluded. Median verification had zero mismatches.
- Live HeiGIT request returned HTTP 200, and the full Django endpoint returned HTTP 200 for Austin–Dallas (196.32 miles) and Austin–El Paso (578.62 miles). The longer route selected three corridor stops and estimated $22.74 in additional fuel purchases; the initial tank cost was excluded. The key is in local `.env`, which is ignored by Git and must never be copied into a public repository.

## Continue
1. Install `requirements.txt` in Python 3.12+ with network access.
2. Run migrations and `python manage.py test`.
3. Set your own HeiGIT key in local `.env` and start the server. The existing local key is intentionally not included in the portable source.
4. Call the Postman request and inspect returned GeoJSON, attribution, stop estimates, and disclosures.
