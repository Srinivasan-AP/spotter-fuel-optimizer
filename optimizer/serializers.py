from django.conf import settings
from rest_framework import serializers


class LocationField(serializers.Field):
    """Accepts 'lat,lon' / 'City, ST' strings or {lat, lon} objects; resolution happens in the service layer."""

    def to_internal_value(self, data):
        if isinstance(data, dict) or (isinstance(data, str) and data.strip()):
            return data
        self.fail("invalid")

    def to_representation(self, value):
        return value

    default_error_messages = {"invalid": "Provide 'lat,lon', 'City, ST' or an object with lat and lon."}


class RouteRequestSerializer(serializers.Serializer):
    start = LocationField()
    finish = LocationField()
    corridor_miles = serializers.FloatField(required=False, allow_null=True)
    include_geometry = serializers.BooleanField(required=False, default=True)

    def validate_corridor_miles(self, value):
        if value is None:
            return None
        lo, hi = settings.CORRIDOR_MILES_BOUNDS
        if not (lo <= value <= hi):
            raise serializers.ValidationError(f"corridor_miles must be between {lo:g} and {hi:g}.")
        return value
