import random, unittest
from optimizer.services.optimizer import StopCandidate, optimize_fuel

def candidate(i, mile, price): return StopCandidate(i,str(i),"Town","TX",price,mile,0.0,0.0)
def reference_dp(distance, stops, *, range_miles=500, mpg=10, tank=50):
    """Brute force on exact 0.1-gallon units; test routes use integer-mile points."""
    points=[(s.mile,s.price,s.station_id) for s in sorted(stops,key=lambda s:s.mile)]
    dp={500:0.0}; previous=0
    for i,(mile,price,ident) in enumerate(points+[(distance,0.0,-1)]):
        leg=int(round(mile-previous)); arrival={}
        for fuel,cost in dp.items():
            if leg<=fuel: arrival[fuel-leg]=min(arrival.get(fuel-leg,float("inf")),cost)
        if ident==-1: return min(arrival.values(),default=float("inf"))
        dp={}
        for fuel,cost in arrival.items():
            for added in range(501-fuel):
                nf=fuel+added; nc=cost+added*price/10
                dp[nf]=min(dp.get(nf,float("inf")),nc)
        previous=mile
    return float("inf")

class OptimizerTests(unittest.TestCase):
    def test_start_full_tank_cost_is_excluded(self):
        result=optimize_fuel(600,[candidate(1,400,3.0)])
        self.assertEqual(result["total_cost_usd"],30.0)
        self.assertEqual(result["fuel_purchased_gallons"],10.0)
        self.assertEqual(result["fuel_consumed_gallons"],60.0)
    def test_dynamic_program_matches_brute_force_reference(self):
        cases=[(900,[candidate(1,250,4.0),candidate(2,450,2.0),candidate(3,700,3.0)]),(1200,[candidate(1,300,3.0),candidate(2,550,4.0),candidate(3,850,2.0),candidate(4,1050,5.0)])]
        rng=random.Random(43)
        for _ in range(60):
            distance=rng.choice([650,700,800,950,1100]); positions=sorted(rng.sample(range(80,int(distance)),min(5,int(distance)//180))); stops=[candidate(i+1,p,float(rng.randint(20,55))/10) for i,p in enumerate(positions)]
            # Keep generated cases feasible by adding a station every 400 miles as needed.
            for p in range(400,int(distance),400):
                if not any(abs(s.mile-p)<500 for s in stops): stops.append(candidate(1000+p,p,float(rng.randint(20,55))/10))
            stops.sort(key=lambda s:s.mile); cases.append((distance,stops))
        for distance,stops in cases:
            expected=reference_dp(distance,stops)
            if expected==float("inf"):
                with self.assertRaises(ValueError): optimize_fuel(distance,stops)
            else:
                actual=optimize_fuel(distance,stops)["total_cost_usd"]
                self.assertAlmostEqual(actual,round(expected,2),places=2)
    def test_no_reachable_station_raises(self):
        with self.assertRaises(ValueError): optimize_fuel(700,[candidate(1,600,3.0)])
