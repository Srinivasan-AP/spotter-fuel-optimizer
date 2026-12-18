# Architecture (as implemented - see README "Architecture" and PORTABLE_HANDOFF.md for the current state)

Flow: validate request -> geocode start/finish (provider call(s)) -> ONE directions call -> decode geometry locally ->
select stations near route from local DB (bounding box, then point-to-polyline distance) -> optimise locally -> respond (GeoJSON + stops + cost).

Layout (implemented; routing is OSRM behind a provider interface):
```
config/                 Django settings/urls (env-driven)
optimizer/
  models.py             Station (id, name, city, state, price, lat, lon, geo_precision)
  services/routing.py   provider client (timeouts, retries, error mapping), cache
  services/geo.py       polyline decode, haversine, projection onto route, cumulative distance
  services/stations.py  corridor query
  services/optimizer.py pure-function fuel algorithm (no Django/IO)
  management/commands/import_fuel_prices.py
  views.py serializers.py
tests/  scripts/  data/  docs/
```

## Optimisation model (implemented in optimizer/services/fuel.py, DP-verified)
Stations sit at positions x_i (miles along route) with price p_i; tank 50 gal = 500 mi at 10 MPG. Classic "gas station problem" on a line.
Greedy rule: at each station, if a strictly cheaper station is reachable within a full tank, buy only enough to reach it; otherwise fill the tank (or just enough to reach the destination). Under the model (fixed prices, exact positions, unlimited purchase, start tank full, destination as a zero-price terminal) this is optimal, and it will be unit-tested against a brute-force/DP checker on random instances. Optimality is relative to station positions that are only city-centroid approximations; the README must say so.

Open assumption **[CONFIRM]**: is the initial full tank free (cost counted only for fuel bought) or priced? Proposed default: initial tank excluded from cost, stated in response and README.
