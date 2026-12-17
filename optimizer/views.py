from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .models import Station
from .serializers import OptimizeRequestSerializer, LocationSerializer
from .services.routing import OpenRouteService, RoutingError
from .services.geography import project_point_to_route, haversine_miles
from .services.optimizer import StopCandidate, optimize_fuel
@api_view(["POST"])
def optimize_route(request):
    serializer=OptimizeRequestSerializer(data=request.data)
    if not serializer.is_valid(): return Response(serializer.errors,status=status.HTTP_400_BAD_REQUEST)
    try:
        start=LocationSerializer(data=serializer.validated_data["start"]); start.is_valid(raise_exception=True)
        end=LocationSerializer(data=serializer.validated_data["end"]); end.is_valid(raise_exception=True)
        start_xy=start.resolve(); end_xy=end.resolve()
        route=OpenRouteService().route(start_xy,end_xy)
    except RoutingError as exc: return Response({"detail":str(exc)},status=status.HTTP_502_BAD_GATEWAY)
    miles=route["distance_meters"]/1609.344
    coords=route["geometry"]["coordinates"]
    corridor=float(getattr(settings,"ROUTE_CORRIDOR_MILES",15.0))
    candidates=[]
    # Coarse bounding prefilter limits Python distance work before projecting.
    latitudes=[c[1] for c in coords]; longitudes=[c[0] for c in coords]
    lat_pad=corridor/69.0; lon_pad=corridor/max(10.0,69.0*__import__("math").cos(__import__("math").radians(sum(latitudes)/len(latitudes))))
    qs=Station.objects.filter(latitude__isnull=False,longitude__isnull=False,latitude__gte=min(latitudes)-lat_pad,latitude__lte=max(latitudes)+lat_pad,longitude__gte=min(longitudes)-lon_pad,longitude__lte=max(longitudes)+lon_pad)
    geometry_miles=sum(haversine_miles(a,b) for a,b in zip(coords,coords[1:]))
    scale=(miles/geometry_miles) if geometry_miles else 1.0
    for row in qs.iterator():
        cross,along=project_point_to_route((row.longitude,row.latitude),coords)
        if cross<=corridor:
            along *= scale
            candidates.append(StopCandidate(row.station_id,row.name,row.city,row.state,float(row.price),along,row.latitude,row.longitude))
    try: result=optimize_fuel(miles,candidates)
    except ValueError as exc: return Response({"detail":str(exc),"route_distance_miles":round(miles,2)},status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    return Response({"route":{"distance_miles":round(miles,2),"duration_minutes":round(route["duration_seconds"]/60,1),"geometry":route["geometry"],"attribution":route["attribution"]},"fuel":{"range_miles":500,"tank_gallons":50,"mpg":10,"fuel_consumed_gallons":result["fuel_consumed_gallons"],"fuel_purchased_gallons":result["fuel_purchased_gallons"],"total_cost_usd":result["total_cost_usd"],"initial_tank_cost_included":False},"stops":result["stops"],"data_quality":{"station_coordinates":"US Census Gazetteer city/place internal points; approximate centroids, not truckstop coordinates","corridor_tolerance_miles":corridor,"corridor_match_uncertainty":"Centroid offsets and nearest-polyline matching can include off-route locations or omit reachable stops; detours are not individually routed.","fuel_prices":"Source CSV values; repeated station IDs use median after exact-row deduplication; no price timestamp or grade is supplied."}})
