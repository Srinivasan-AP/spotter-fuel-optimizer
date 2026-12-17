from rest_framework import serializers
from .models import Place
US_STATES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())
class LocationSerializer(serializers.Serializer):
    city = serializers.CharField(max_length=120, required=False)
    state = serializers.CharField(min_length=2, max_length=2, required=False)
    latitude = serializers.FloatField(required=False, min_value=-90, max_value=90)
    longitude = serializers.FloatField(required=False, min_value=-180, max_value=180)
    def validate(self, attrs):
        city_mode = "city" in attrs or "state" in attrs
        coord_mode = "latitude" in attrs or "longitude" in attrs
        if city_mode == coord_mode:
            raise serializers.ValidationError("Provide either city and state, or latitude and longitude.")
        if city_mode:
            if not attrs.get("city") or not attrs.get("state"):
                raise serializers.ValidationError("Both city and state are required.")
            attrs["city"] = attrs["city"].strip()
            attrs["state"] = attrs["state"].strip().upper()
            if attrs["state"] not in US_STATES:
                raise serializers.ValidationError({"state": "Use a US state or DC postal abbreviation."})
        elif not ("latitude" in attrs and "longitude" in attrs):
            raise serializers.ValidationError("Both latitude and longitude are required.")
        return attrs
    def resolve(self):
        from .services.geography import is_us_coordinate
        d = self.validated_data
        if "city" in d:
            matches = Place.objects.filter(name__iexact=d["city"], state=d["state"]).values_list("latitude", "longitude").distinct()
            pts = list(matches)
            if not pts:
                raise serializers.ValidationError({"city": "City/state not found in imported Census Gazetteer Places."})
            if len(pts) != 1:
                raise serializers.ValidationError({"city": "City/state maps to multiple Census places; use coordinates."})
            lat, lon = pts[0]
        else:
            lat, lon = d["latitude"], d["longitude"]
            if not is_us_coordinate(lat, lon):
                raise serializers.ValidationError("Coordinates are outside the supported US Gazetteer coverage bounds.")
        return float(lon), float(lat)
class OptimizeRequestSerializer(serializers.Serializer):
    start = LocationSerializer()
    end = LocationSerializer()
