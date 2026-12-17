# Loom demo script (4–6 minutes)

1. **Goal:** “This API returns a US driving route and a minimum-cost fuel plan for a 50-gallon, 10 MPG vehicle with a 500-mile range.”
2. **Show the repository:** API view, routing client, pure optimizer, import command, tests and Postman collection.
3. **Show CSV analysis:** 8,151 rows, 26 exact duplicates, median for repeated station IDs, Canadian records excluded, no supplied coordinates, and no price date/fuel grade.
4. **Run setup:** Do not reveal the `.env` provider key. Show the Gazetteer import: 6,120 stations imported, 506 unmatched/ambiguous station IDs skipped, 26 exact duplicates removed, and 620 Canadian rows excluded.
5. **Send Postman request:** Use two city/state inputs and show route GeoJSON, distance, stops, gallons and purchase cost.
6. **Explain assumptions:** Census internal points approximate cities; the 15-mile corridor is a heuristic, and actual station detours are not computed. The initial full tank cost is excluded.
7. **Show verification:** Run `python manage.py test`. The optimizer is compared with an independent exhaustive reference, and route calls are mocked.
8. **Close:** Point to README setup, API docs and portable handoff.
