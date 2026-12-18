import pytest

from optimizer.services.geo import (MILES_PER_DEG_LAT, RouteIndex, decode_polyline, encode_polyline, haversine_miles)
from tests.fakes import meridian_route


def test_haversine_one_degree_latitude():
    assert haversine_miles(30, -97, 31, -97) == pytest.approx(MILES_PER_DEG_LAT, rel=1e-9)
    assert haversine_miles(30, -97, 30, -97) == 0


def test_polyline_roundtrip_and_known_google_example():
    assert decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
    pts = [(35.12345, -97.54321), (35.2, -97.6), (36.0, -98.1)]
    flat = lambda c: [v for p in c for v in p]  # noqa: E731
    assert flat(decode_polyline(encode_polyline(pts))) == pytest.approx(flat(pts))
    assert flat(decode_polyline(encode_polyline(pts, 6), 6)) == pytest.approx(flat(pts))


def test_match_position_and_distance_on_meridian():
    idx = RouteIndex(meridian_route(30, 40, -97), tolerance_miles=10)
    m = idx.match(35.0, -97.0)
    assert m.position_miles == pytest.approx(5 * MILES_PER_DEG_LAT, abs=1e-6)
    assert m.distance_miles == pytest.approx(0, abs=1e-6)
    # 0.1 deg of longitude at 35N is ~5.66 miles off the route
    off = idx.match(35.0, -96.9)
    assert off.distance_miles == pytest.approx(0.1 * 69.093 * 0.8192, rel=0.01)
    assert off.position_miles == pytest.approx(5 * MILES_PER_DEG_LAT, abs=0.1)


def test_outside_tolerance_returns_none_and_tolerance_is_configurable():
    route = meridian_route(30, 40, -97)
    assert RouteIndex(route, 10).match(35.0, -96.7) is None  # ~17 mi away
    assert RouteIndex(route, 25).match(35.0, -96.7) is not None


def test_points_before_start_and_past_end_clamp_to_endpoints_if_close():
    idx = RouteIndex(meridian_route(30, 40, -97), 10)
    assert idx.match(29.95, -97.0).position_miles == pytest.approx(0)
    assert idx.match(40.05, -97.0).position_miles == pytest.approx(idx.total_miles)
    assert idx.match(41.0, -97.0) is None


def test_total_miles_scaling_to_provider_distance():
    idx = RouteIndex(meridian_route(30, 40, -97), 10, total_miles=1000.0)
    assert idx.total_miles == pytest.approx(1000.0)
    assert idx.match(40.0, -97.0).position_miles == pytest.approx(1000.0)


def test_bbox_covers_route_plus_tolerance():
    idx = RouteIndex(meridian_route(30, 40, -97), 10)
    min_lat, max_lat, min_lon, max_lon = idx.bbox
    assert min_lat < 30 and max_lat > 40 and min_lon < -97 < max_lon


def test_long_diagonal_segment_still_found():
    idx = RouteIndex([(30.0, -100.0), (36.0, -92.0)], 5)  # one ~600 mi segment spanning many grid cells
    m = idx.match(33.0, -96.0)
    assert m is not None and m.distance_miles < 5


def test_needs_two_points():
    with pytest.raises(ValueError):
        RouteIndex([(30, -97)], 10)
