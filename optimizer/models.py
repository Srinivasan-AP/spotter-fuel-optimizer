from django.db import models
class Place(models.Model):
    name = models.CharField(max_length=120)
    state = models.CharField(max_length=2)
    latitude = models.FloatField()
    longitude = models.FloatField()
    class Meta:
        constraints = [models.UniqueConstraint(fields=["name", "state", "latitude", "longitude"], name="unique_place_point")]
        indexes = [models.Index(fields=["state", "name"])]
class Station(models.Model):
    station_id = models.BigIntegerField(primary_key=True)
    name = models.CharField(max_length=255)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=2)
    price = models.DecimalField(max_digits=10, decimal_places=5)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    geo_precision = models.CharField(max_length=32, default="census_place_internal_point")
    class Meta:
        indexes = [models.Index(fields=["state", "city"])]
