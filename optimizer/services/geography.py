import math
# Geographic bounds are a coarse input guard; city/state lookups are stronger evidence.
def is_us_coordinate(lat, lon):
    return 17.0 <= lat <= 72.0 and -180.0 <= lon <= -64.0

def haversine_miles(a, b):
    lon1, lat1 = a; lon2, lat2 = b
    rad = math.radians
    dlat, dlon = rad(lat2-lat1), rad(lon2-lon1)
    h = math.sin(dlat/2)**2 + math.cos(rad(lat1))*math.cos(rad(lat2))*math.sin(dlon/2)**2
    return 3958.7613 * 2 * math.asin(min(1.0, math.sqrt(h)))

def project_point_to_route(point, coords):
    """Return nearest distance from point to route (miles) and position along route (miles)."""
    if len(coords) < 2: raise ValueError("Route geometry needs at least two coordinates")
    cumulative=0.0; best=(float("inf"), 0.0)
    for a,b in zip(coords, coords[1:]):
        seg=haversine_miles(a,b)
        lat0=math.radians((a[1]+b[1]+point[1])/3)
        sx=(b[0]-a[0])*math.cos(lat0); sy=b[1]-a[1]
        px=(point[0]-a[0])*math.cos(lat0); py=point[1]-a[1]
        den=sx*sx+sy*sy
        t=0.0 if den==0 else max(0.0,min(1.0,(px*sx+py*sy)/den))
        q=(a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1]))
        cross=haversine_miles(point,q)
        if cross < best[0]: best=(cross,cumulative+t*seg)
        cumulative += seg
    return best
