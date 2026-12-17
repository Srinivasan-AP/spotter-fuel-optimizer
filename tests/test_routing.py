import unittest
from unittest.mock import Mock
from optimizer.services.routing import OpenRouteService

class RoutingClientTests(unittest.TestCase):
    def test_geojson_route_uses_one_current_endpoint_request(self):
        response=Mock(); response.json.return_value={"features":[{"geometry":{"type":"LineString","coordinates":[[-97.7,30.2],[-96.8,32.8]]},"properties":{"summary":{"distance":300000,"duration":12000}}}],"metadata":{"attribution":"test attribution"}}
        response.raise_for_status.return_value=None
        session=Mock(); session.post.return_value=response
        result=OpenRouteService(api_key="test-key",session=session).route((-97.7,30.2),(-96.8,32.8))
        self.assertEqual(session.post.call_count,1)
        args,kwargs=session.post.call_args
        self.assertEqual(args[0],"https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson")
        self.assertEqual(kwargs["json"]["coordinates"],[[-97.7,30.2],[-96.8,32.8]])
        self.assertEqual(kwargs["headers"]["Authorization"],"test-key")
        self.assertEqual(result["distance_meters"],300000)
        self.assertEqual(result["geometry"]["type"],"LineString")
        self.assertEqual(result["attribution"],"test attribution")
    def test_missing_key_fails_before_network(self):
        session=Mock()
        with self.assertRaises(Exception): OpenRouteService(api_key="",session=session).route((0,0),(1,1))
        session.post.assert_not_called()
