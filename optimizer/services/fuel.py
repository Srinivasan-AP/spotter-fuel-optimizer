"""Pure fuel-stop optimiser (no Django, no I/O).

Model ("gas station problem" on a line)
---------------------------------------
* The vehicle drives a route of ``route_miles``; candidate stations sit at ``position`` miles along it.
* Tank holds ``range_miles`` of fuel (50 gal * 10 MPG = 500 mi). It STARTS FULL and that initial fuel is free
  (not part of the cost); only fuel purchased at stations is paid for.
* Prices are fixed, fuel is divisible, no purchase is possible between stations, and the trip must end with
  fuel >= 0 (leftover fuel at the destination is not refunded).

Greedy rule (provably optimal for this model; verified against an exact DP in tests/test_fuel_algorithm.py):
  at node i, look at every node reachable with a full tank.
    - if some node is STRICTLY cheaper than i, drive to the NEAREST such node, buying only the shortfall;
    - otherwise fill the tank and drive to the cheapest reachable node (ties: farthest, i.e. fewer stops).
  The start is a price-0 node where nothing can be bought (the tank is already full); the destination is a
  price-0 terminal node.

Optimality is relative to the *model inputs*. Real-world accuracy additionally depends on station coordinates
(city centroids), price freshness, and detours, none of which this module can know.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Sequence

EPS = 1e-6


class InfeasibleRoute(Exception):
    """No station is reachable: the route cannot be completed on a 500 mi tank."""

    def __init__(self, from_miles: float, to_miles: float, range_miles: float, last_station: Any = None):
        self.from_miles = from_miles
        self.to_miles = to_miles
        self.range_miles = range_miles
        self.last_station = last_station
        super().__init__(
            f"No fuel station within {range_miles:g} miles after mile {from_miles:.1f}; "
            f"next reachable point is at mile {to_miles:.1f} (gap {to_miles - from_miles:.1f} mi)."
        )


@dataclass(frozen=True)
class Candidate:
    key: Any
    position: float  # miles from route start
    price: float  # USD per gallon


@dataclass
class Stop:
    candidate: Candidate
    gallons: float
    fuel_before_gallons: float  # on arrival
    fuel_after_gallons: float  # after purchase
    cost: float = 0.0


@dataclass
class FuelPlan:
    route_miles: float
    stops: List[Stop] = field(default_factory=list)
    gallons_consumed: float = 0.0
    gallons_purchased: float = 0.0
    initial_gallons: float = 0.0
    ending_gallons: float = 0.0
    total_cost: float = 0.0


@dataclass(frozen=True)
class _Node:
    position: float
    price: float
    candidate: Candidate | None  # None for start / destination
    kind: str  # 'start' | 'station' | 'dest'


def plan_fuel_stops(
    route_miles: float,
    candidates: Sequence[Candidate],
    range_miles: float = 500.0,
    mpg: float = 10.0,
) -> FuelPlan:
    if route_miles < 0 or range_miles <= 0 or mpg <= 0:
        raise ValueError("route_miles must be >= 0; range_miles and mpg must be > 0")

    nodes = [_Node(0.0, 0.0, None, "start")]
    usable = sorted((c for c in candidates if -EPS <= c.position <= route_miles + EPS), key=lambda c: (c.position, c.price))
    nodes += [_Node(min(max(c.position, 0.0), route_miles), c.price, c, "station") for c in usable]
    nodes.append(_Node(route_miles, 0.0, None, "dest"))

    plan = FuelPlan(route_miles=route_miles, initial_gallons=range_miles / mpg)
    plan.gallons_consumed = route_miles / mpg
    fuel = range_miles  # miles of range in the tank
    i, last = 0, len(nodes) - 1

    while i != last:
        here = nodes[i]
        reach: List[int] = []
        for j in range(i + 1, len(nodes)):
            if nodes[j].position - here.position <= range_miles + EPS:
                reach.append(j)
            else:
                break
        if not reach:
            raise InfeasibleRoute(here.position, nodes[i + 1].position, range_miles, here.candidate)

        target = next((j for j in reach if nodes[j].price < here.price - EPS), None)
        if target is not None:
            buy = max(0.0, nodes[target].position - here.position - fuel)
        else:
            lowest = min(nodes[j].price for j in reach)
            target = max(j for j in reach if nodes[j].price <= lowest + EPS)
            buy = range_miles - fuel if here.kind == "station" else 0.0

        if here.kind == "start":
            buy = 0.0
        if buy > EPS and here.kind == "station":
            gallons = buy / mpg
            plan.stops.append(
                Stop(
                    candidate=here.candidate,
                    gallons=gallons,
                    fuel_before_gallons=fuel / mpg,
                    fuel_after_gallons=(fuel + buy) / mpg,
                    cost=gallons * here.price,
                )
            )
            plan.gallons_purchased += gallons
            plan.total_cost += gallons * here.price
            fuel += buy
        fuel -= nodes[target].position - here.position
        if fuel < -EPS:  # defensive: would indicate a bug in the rule above
            raise AssertionError("negative fuel")
        i = target

    plan.ending_gallons = max(fuel, 0.0) / mpg
    return plan
