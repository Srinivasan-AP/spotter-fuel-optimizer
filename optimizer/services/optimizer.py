from dataclasses import dataclass
import math

@dataclass(frozen=True)
class StopCandidate:
    station_id: int
    name: str
    city: str
    state: str
    price: float
    mile: float
    latitude: float
    longitude: float

def optimize_fuel(route_miles, stations, *, range_miles=500.0, tank_gallons=50.0, mpg=10.0):
    """Find a minimum-cost fuel plan by dynamic programming on a 1-mile grid.

    One state unit is 0.1 gallon, which equals one mile of range at 10 MPG.
    A station's projected along-route position is rounded forward to the next
    mile, and the route length is rounded up, making discretization conservative.
    Initial fuel is full and its purchase cost is excluded.
    """
    if route_miles < 0 or range_miles <= 0 or tank_gallons <= 0 or mpg <= 0:
        raise ValueError("Route and vehicle parameters must be positive")
    if abs(mpg-10.0)>1e-9 or abs(range_miles-tank_gallons*mpg)>1e-9:
        raise ValueError("The discrete optimizer currently requires 10 MPG and range equal to tank capacity")
    capacity=int(round(tank_gallons*10))
    total_miles=int(math.ceil(route_miles))
    if total_miles <= capacity:
        return {"stops":[],"fuel_purchased_gallons":0.0,"fuel_consumed_gallons":round(route_miles/mpg,4),"total_cost_usd":0.0}
    by_mile={}
    for s in stations:
        mile=int(math.ceil(s.mile-1e-9))
        if 0 < mile < total_miles:
            old=by_mile.get(mile)
            if old is None or (s.price,s.station_id)<(old.price,old.station_id): by_mile[mile]=s
    infinity=float("inf")
    arrival=[infinity]*(capacity+1); arrival[capacity]=0.0
    choices=[]
    for mile in range(total_miles):
        station=by_mile.get(mile)
        if station is None:
            post=arrival
            parent=list(range(capacity+1))
        else:
            post=[infinity]*(capacity+1); parent=[None]*(capacity+1)
            best=infinity; best_arrival=None; unit_price=station.price/10.0
            for fuel_after in range(capacity+1):
                value=arrival[fuel_after]-fuel_after*unit_price
                if value<best:
                    best=value; best_arrival=fuel_after
                if best_arrival is not None:
                    post[fuel_after]=best+fuel_after*unit_price
                    parent[fuel_after]=best_arrival
        choices.append(parent)
        arrival=[post[fuel+1] for fuel in range(capacity)]+[infinity]
    final_fuel=min(range(capacity+1),key=arrival.__getitem__)
    if not math.isfinite(arrival[final_fuel]):
        raise ValueError("No fuel station is reachable before the tank is empty")
    chosen=[]; current=final_fuel
    for mile in range(total_miles-1,-1,-1):
        after_travel=current+1
        parent=choices[mile]
        before_refuel=parent[after_travel]
        station=by_mile.get(mile)
        if station is not None and before_refuel is not None and after_travel>before_refuel:
            units=after_travel-before_refuel; gallons=units/10.0
            chosen.append({"station_id":station.station_id,"name":station.name,"city":station.city,"state":station.state,"price_per_gallon":round(station.price,5),"gallons_purchased":round(gallons,4),"cost_usd":round(gallons*station.price,2),"position_miles":round(station.mile,2),"latitude":station.latitude,"longitude":station.longitude})
        if before_refuel is None: raise ValueError("Unable to reconstruct the fuel plan")
        current=before_refuel
    chosen.reverse()
    purchased=sum(stop["gallons_purchased"] for stop in chosen)
    cost=sum(stop["cost_usd"] for stop in chosen)
    return {"stops":chosen,"fuel_purchased_gallons":round(purchased,4),"fuel_consumed_gallons":round(route_miles/mpg,4),"total_cost_usd":round(cost,2)}
