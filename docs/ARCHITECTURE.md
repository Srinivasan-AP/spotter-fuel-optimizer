# Architecture

Request validation accepts either Census city/state labels or latitude/longitude. City/state is resolved locally from imported Census Places. Exactly one hosted HeiGIT/OpenRouteService Directions V2 call returns the driving route and GeoJSON line. Candidate stations are selected from a latitude/longitude bounding prefilter, then projected onto the route polyline locally. No geocoder or directions API is called per station. The optimizer uses a one-mile dynamic-programming grid and minimizes purchases at candidate prices while preserving the full-tank limit. The endpoint returns route, estimates, and explicit data quality notes.

## Components

- `optimizer/models.py`: local Gazetteer place points and aggregated station prices.
- `optimizer/management/commands/import_fuel_prices.py`: normalized import, exact duplicate removal, Canada exclusion, unique city matching, median price aggregation.
- `optimizer/services/routing.py`: authenticated one-request HeiGIT Directions v2 client with timeouts and normalized errors.
- `optimizer/services/geography.py`: haversine distance and nearest point on route segment.
- `optimizer/services/optimizer.py`: pure dynamic program on mile/fuel-unit states; independent exhaustive reference in tests.
- `optimizer/views.py`: API orchestration and provider/corridor data-quality response.
- SQLite is selected for an uncomplicated portable assessment checkout; it can be swapped for PostgreSQL without changing the optimizer.

## Cost and location assumptions

The initial tank starts full; its cost is sunk and excluded. Route distance divided by 10 MPG reports total fuel consumed; stop gallons report purchases. Centroid accuracy and route corridor matching are the dominant uncertainty. A one-mile bin rounds station positions forward and total route length upward, so fuel feasibility errs conservatively. ORS driving-car profiles are standard-car routing, not heavy-truck restrictions or commercial-vehicle navigation.
