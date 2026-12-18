# Routing provider notes (Milestone 2)

**Decision:** OSRM behind `RoutingProvider` (`optimizer/services/routing.py`); default `https://router.project-osrm.org`,
configurable with `OSRM_BASE_URL` / `OSRM_PROFILE` / `OSRM_TIMEOUT_SECONDS`; other providers plug in via `ROUTING_PROVIDER`.

**Public demo server caveats (NOT verified from an authoritative page in this session; confirm before relying on them):**
the OSRM project describes router.project-osrm.org as a demo instance - treat it as best-effort, no SLA, light non-commercial
use only, and expect HTTP 429/5xx under load. Third-party sources note the OSM wiki lists other hosted/commercial OSRM options.
The code maps 429/5xx/timeouts to clean 502/504 JSON errors. For real traffic, self-host OSRM (US extract) and set `OSRM_BASE_URL`.
Not verified live: this sandbox's proxy blocks router.project-osrm.org (HTTP 403), so the OSRM response format is implemented from
the documented `/route/v1/{profile}/{lon,lat;lon,lat}?overview=full&geometries=geojson` API and tested with mocked HTTP only.

**External-call budget per request:** 1 directions call (0 if the same start/finish was cached), 0 geocoding calls for
`lat,lon` / `{lat,lon}` / `"City, ST"` (resolved from the local gazetteer table). Nominatim is opt-in (`GEOCODER=nominatim`).
Stations are matched to the route locally (bbox query + grid-indexed point-to-polyline distance): zero per-station calls.

**Django:** latest stable on PyPI at time of build is 6.1.4 (Python 3.13); `requirements.txt` pins `>=6.1,<6.2`. DRF 3.18.3.
