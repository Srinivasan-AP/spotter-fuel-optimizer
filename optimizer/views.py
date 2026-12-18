from django.db.models import Count
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from .exceptions import ApiError
from .models import ImportRun, Station
from .serializers import RouteRequestSerializer
from .services.planner import plan_trip


def error_response(code, message, http_status, details=None):
    return Response({"error": {"code": code, "message": message, "details": details or {}}}, status=http_status)


def api_exception_handler(exc, context):
    """Uniform {"error": {code, message, details}} envelope for framework-level errors (bad JSON, 405, throttling)."""
    resp = exception_handler(exc, context)
    if resp is None:
        return None
    codes = {400: "bad_request", 405: "method_not_allowed", 429: "throttled", 415: "unsupported_media_type"}
    detail = resp.data.get("detail") if isinstance(resp.data, dict) else None
    resp.data = {"error": {"code": codes.get(resp.status_code, "error"), "message": str(detail or "Request failed"), "details": {}}}
    return resp


class RouteOptimizeView(APIView):
    """POST {start, finish, corridor_miles?, include_geometry?} -> route, fuel stops, total cost, map GeoJSON."""

    def post(self, request):
        ser = RouteRequestSerializer(data=request.data)
        if not ser.is_valid():
            return error_response("validation_error", "Invalid request body", status.HTTP_400_BAD_REQUEST, ser.errors)
        d = ser.validated_data
        try:
            result = plan_trip(d["start"], d["finish"], d.get("corridor_miles"), d["include_geometry"])
        except ApiError as exc:
            return error_response(exc.code, exc.message, exc.status, exc.details)
        return Response(result)


class HealthView(APIView):
    def get(self, request):
        counts = dict(Station.objects.values_list("status").annotate(n=Count("id")))
        last = ImportRun.objects.filter(kind="fuel_prices").order_by("-created_at").first()
        return Response({"status": "ok", "stations_by_status": counts, "usable_stations": counts.get(Station.Status.OK, 0),
                         "last_fuel_import": last.stats if last else None})
