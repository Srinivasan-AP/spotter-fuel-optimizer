from unittest.mock import patch
from rest_framework.test import APITestCase
from optimizer.models import Place, Station

class OptimizeEndpointTests(APITestCase):
    def setUp(self):
        Place.objects.create(name="Austin",state="TX",latitude=30.2672,longitude=-97.7431)
        Place.objects.create(name="Dallas",state="TX",latitude=32.7767,longitude=-96.7970)
    @patch("optimizer.views.OpenRouteService.route")
    def test_city_route_returns_geometry_and_sunk_initial_tank(self, route):
        route.return_value={"geometry":{"type":"LineString","coordinates":[[-97.7431,30.2672],[-96.7970,32.7767]]},"distance_meters":320000,"duration_seconds":10000,"attribution":"ORS + OSM"}
        response=self.client.post("/api/v1/route/optimize/",{"start":{"city":"Austin","state":"TX"},"end":{"city":"Dallas","state":"TX"}},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(route.call_count,1)
        self.assertEqual(response.data["fuel"]["total_cost_usd"],0.0)
        self.assertFalse(response.data["fuel"]["initial_tank_cost_included"])
        self.assertEqual(response.data["route"]["geometry"]["type"],"LineString")
    @patch("optimizer.views.OpenRouteService.route")
    def test_route_candidate_station_is_matched_and_purchase_cost_returned(self, route):
        Station.objects.create(station_id=501,name="Road stop",city="Route City",state="TX",price="3.00000",latitude=0.0,longitude=-94.2)
        route.return_value={"geometry":{"type":"LineString","coordinates":[[-100.0,0.0],[-90.0,0.0]]},"distance_meters":650*1609.344,"duration_seconds":40000,"attribution":"ORS + OSM"}
        response=self.client.post("/api/v1/route/optimize/",{"start":{"city":"Austin","state":"TX"},"end":{"city":"Dallas","state":"TX"}},format="json")
        self.assertEqual(response.status_code,200)
        self.assertEqual(route.call_count,1)
        self.assertEqual([stop["station_id"] for stop in response.data["stops"]],[501])
        self.assertEqual(response.data["fuel"]["fuel_purchased_gallons"],15.0)
        self.assertEqual(response.data["fuel"]["total_cost_usd"],45.0)

    def test_invalid_state_is_rejected_without_route_call(self):
        with patch("optimizer.views.OpenRouteService.route") as route:
            response=self.client.post("/api/v1/route/optimize/",{"start":{"city":"Toronto","state":"ON"},"end":{"city":"Dallas","state":"TX"}},format="json")
        self.assertEqual(response.status_code,400)
        route.assert_not_called()
