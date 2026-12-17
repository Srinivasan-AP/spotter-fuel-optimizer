# Free routing provider review

Reviewed 17 December 2026 using provider documentation and terms. All three options cover US road routing through OpenStreetMap-derived networks; none of these public consumer profiles is a commercial truck routing profile.

| Provider | Free hosted allowance / terms | Fit for this API |
|---|---|---|
| HeiGIT openrouteservice Standard | Free API key; 2,000 Directions requests per 24-hour quota window and 40 per sliding minute; API responses require attribution. New host is `api.heigit.org`; old `api.openrouteservice.org` host was removed 24 Nov 2026. | Selected. One route call returns GeoJSON plus route distance/duration; sufficient allowance for an assessment demo and suitable for server-side requests. Daily/minute limits are explicit. |
| GraphHopper Directions API Free | 500 credits/day; maximum 5 locations per request. Free plan is non-commercial; commercial production use requires inquiry/approval. A two-point route normally costs one credit. | Technically suitable, but the free plan's commercial-use restriction and lower daily allowance make it a weaker fit for a GitHub-ready service. |
| OSRM public demo (`router.project-osrm.org`) | Demo server is for reasonable non-commercial use; community guidance says no more than one request/second. No uptime/latency/data freshness guarantees; attribution to OSRM and OSM required; access can be withdrawn. | Useful for local experiments. Not selected as the API backend because it is a volunteer-operated demo without an SLA or stable quota contract. Self-hosting is possible but requires hosting and maintaining map extracts and routing infrastructure. |

## Selected integration

Use the hosted openrouteservice Directions v2 `driving-car` GeoJSON endpoint:

`POST https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson`

Coordinates are sent as `[longitude, latitude]`, exactly two input points. It is one request per optimization; all station projection and fuel planning are local. The endpoint does not call the provider for geocoding or individual station detours. The Standard plan's published Directions limit is 2,000/day and 40/minute; routing-distance limits also apply (the documented driving profile maximum is 6,000 km). Keep the exact provider response attribution in API output and UI. The hosted Terms page states provider result licensing under CC-BY 4.0 and disclaims routing accuracy. Recheck account dashboard quotas and current Terms before deployment because the provider may change plan limits, hostnames, and terms.

## Sources

- [openrouteservice Standard plans and published quotas](https://openrouteservice.org/plans/)
- [openrouteservice endpoint restrictions](https://openrouteservice.org/restrictions/)
- [HeiGIT API hostname retirement announcement](https://ask.openrouteservice.org/t/url-api-openrouteservice-org-removed/8189)
- [openrouteservice Directions v2 request and GeoJSON response](https://giscience.github.io/openrouteservice/api-reference/endpoints/directions/requests-and-return-types)
- [openrouteservice Terms of Service](https://openrouteservice.org/terms-of-service/)
- [GraphHopper Free plan pricing and limits](https://www.graphhopper.com/pricing/)
- [GraphHopper API credit costs](https://www.graphhopper.com/faq/what-is-one-credit/)
- [GraphHopper API terms for free-plan use](https://www.graphhopper.com/terms/)
- [OSRM demo server policy](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server)
