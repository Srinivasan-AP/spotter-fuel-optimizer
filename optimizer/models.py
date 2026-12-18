from django.db import models


class Place(models.Model):
    """US Census Gazetteer 'place' (city/town/CDP) with its internal-point centroid. Loaded by import_gazetteer."""

    geoid = models.CharField(max_length=12, unique=True)
    state = models.CharField(max_length=2, db_index=True)
    name = models.CharField(max_length=120)
    name_key = models.CharField(max_length=120)  # normalised name used for matching (see optimizer.text)
    latitude = models.FloatField()
    longitude = models.FloatField()
    land_sq_mi = models.FloatField(default=0)

    class Meta:
        indexes = [models.Index(fields=["state", "name_key"])]

    def __str__(self):
        return f"{self.name}, {self.state}"


class Station(models.Model):
    class Status(models.TextChoices):
        OK = "ok", "Located (city centroid)"
        UNMATCHED = "unmatched_city", "City not found in gazetteer"
        AMBIGUOUS = "ambiguous_city", "Several far-apart gazetteer matches"
        NON_US = "non_us", "Outside the USA (excluded)"
        NO_GAZETTEER = "no_gazetteer", "Gazetteer not loaded yet"

    opis_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=200)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2, db_index=True)
    rack_id = models.IntegerField()
    price = models.DecimalField(max_digits=9, decimal_places=6)  # median over de-duplicated CSV rows
    price_min = models.DecimalField(max_digits=9, decimal_places=6)
    price_max = models.DecimalField(max_digits=9, decimal_places=6)
    price_rows = models.PositiveIntegerField(default=1)  # distinct price rows merged into `price`
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    # Honest precision label: coordinates are the CITY CENTROID, not the station's real location.
    geo_precision = models.CharField(max_length=20, default="none")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NO_GAZETTEER, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["latitude", "longitude"])]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"


class ImportRun(models.Model):
    kind = models.CharField(max_length=30)
    created_at = models.DateTimeField(auto_now_add=True)
    stats = models.JSONField(default=dict)
