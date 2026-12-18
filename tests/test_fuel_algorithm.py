import random

import pytest

from optimizer.services.fuel import Candidate, InfeasibleRoute, plan_fuel_stops
from tests.reference_dp import dp_min_cost


def C(key, pos, price):
    return Candidate(key, pos, price)


def test_short_trip_needs_no_stops_and_costs_nothing():
    plan = plan_fuel_stops(300, [C("a", 100, 3.0)])
    assert plan.stops == []
    assert plan.total_cost == 0
    assert plan.gallons_consumed == pytest.approx(30)
    assert plan.gallons_purchased == 0
    assert plan.ending_gallons == pytest.approx(20)  # 50 gal initial - 30 consumed


def test_exactly_one_full_tank_needs_no_stops():
    assert plan_fuel_stops(500, []).stops == []


def test_hand_computed_example():
    plan = plan_fuel_stops(1200, [C("a", 400, 3.5), C("b", 700, 3.0), C("c", 900, 4.0)])
    assert [(s.candidate.key, round(s.gallons, 6)) for s in plan.stops] == [("a", 20.0), ("b", 50.0)]
    assert plan.total_cost == pytest.approx(70 + 150)
    assert plan.ending_gallons == pytest.approx(0)


def test_fuel_balance_purchased_equals_consumed_minus_initial_plus_ending():
    plan = plan_fuel_stops(1800, [C(i, 300 * i, 3 + (i % 3) * 0.2) for i in range(1, 6)])
    assert plan.gallons_purchased == pytest.approx(plan.gallons_consumed - plan.initial_gallons + plan.ending_gallons)


def test_cheap_station_far_ahead_is_not_bought_from_early():
    # cheap fuel at 450; pricey station at 200: should buy only the minimum before the cheap one
    plan = plan_fuel_stops(900, [C("exp", 200, 5.0), C("cheap", 450, 2.0)])
    assert [s.candidate.key for s in plan.stops] == ["cheap"]


def test_infeasible_gap_raises_with_details():
    with pytest.raises(InfeasibleRoute) as e:
        plan_fuel_stops(1500, [C("a", 400, 3.0), C("b", 1000, 3.0)])
    assert e.value.from_miles == 400 and e.value.to_miles == 1000


def test_no_station_and_long_route_is_infeasible():
    with pytest.raises(InfeasibleRoute):
        plan_fuel_stops(501, [])


def test_stations_beyond_destination_ignored():
    plan = plan_fuel_stops(300, [C("x", 350, 1.0)])
    assert plan.stops == []


def test_same_position_picks_cheaper():
    plan = plan_fuel_stops(800, [C("hi", 400, 4.0), C("lo", 400, 3.0)])
    assert [s.candidate.key for s in plan.stops] == ["lo"]


def test_stops_never_exceed_tank_and_fuel_never_negative():
    rnd = random.Random(7)
    for _ in range(200):
        L = rnd.randint(500, 3000)
        cands = [C(i, rnd.randint(0, L), round(rnd.uniform(2.5, 5), 3)) for i in range(rnd.randint(5, 40))]
        try:
            plan = plan_fuel_stops(L, cands)
        except InfeasibleRoute:
            continue
        for s in plan.stops:
            assert s.fuel_before_gallons >= -1e-6
            assert s.fuel_after_gallons <= 50 + 1e-6


@pytest.mark.parametrize("seed", range(5))
def test_greedy_matches_exact_dp_on_random_instances(seed):
    """Core verification: greedy total cost == exact DP optimum (or both infeasible)."""
    rnd = random.Random(1000 + seed)
    for _ in range(400):
        R = rnd.choice([10, 20, 30, 50])
        L = rnd.randint(1, 5 * R)
        n = rnd.randint(0, 14)
        stations = [(rnd.randint(0, L), rnd.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, rnd.uniform(1, 10)])) for _ in range(n)]
        expected = dp_min_cost(L, stations, R, mpg=1.0)
        cands = [C(i, p, c) for i, (p, c) in enumerate(stations)]
        if expected is None:
            with pytest.raises(InfeasibleRoute):
                plan_fuel_stops(L, cands, range_miles=R, mpg=1.0)
        else:
            got = plan_fuel_stops(L, cands, range_miles=R, mpg=1.0)
            assert got.total_cost == pytest.approx(expected, abs=1e-6), (L, R, stations)


def test_greedy_matches_dp_with_real_mpg_scaling():
    rnd = random.Random(99)
    for _ in range(200):
        L = rnd.randint(1, 2000)
        stations = [(rnd.randint(0, L), round(rnd.uniform(2.5, 5), 2)) for _ in range(rnd.randint(0, 15))]
        expected = dp_min_cost(L, stations, 500, mpg=10.0)
        cands = [C(i, p, c) for i, (p, c) in enumerate(stations)]
        if expected is None:
            with pytest.raises(InfeasibleRoute):
                plan_fuel_stops(L, cands)
        else:
            assert plan_fuel_stops(L, cands).total_cost == pytest.approx(expected, abs=1e-6)
