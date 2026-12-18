"""Independent exact reference: dynamic programme over (node, integer fuel level).

Integer positions + integer purchase units are WLOG: the cost is a linear programme with integral data, so some
optimal solution buys integral amounts. Shares no logic with the greedy implementation.
"""
INF = float("inf")


def dp_min_cost(route_miles, stations, range_miles, mpg=1.0):
    """stations: [(position:int, price:float)]. Returns min purchase cost, or None when infeasible."""
    nodes = [(0, 0.0, "start")]
    nodes += [(p, c, "st") for p, c in sorted(stations) if 0 <= p <= route_miles]
    nodes.append((route_miles, 0.0, "dest"))
    R = int(range_miles)
    dp = [INF] * (R + 1)
    dp[R] = 0.0
    for idx, (pos, price, kind) in enumerate(nodes):
        if kind == "st":  # buy one unit of range at a time (unbounded knapsack style relaxation)
            for f in range(R):
                if dp[f] + price / mpg < dp[f + 1]:
                    dp[f + 1] = dp[f] + price / mpg
        if idx == len(nodes) - 1:
            break
        d = nodes[idx + 1][0] - pos
        nxt = [INF] * (R + 1)
        for f in range(d, R + 1):
            if dp[f] < nxt[f - d]:
                nxt[f - d] = dp[f]
        dp = nxt
    best = min(dp)
    return None if best == INF else best
