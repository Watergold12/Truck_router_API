from django.db import models

class FuelStation(models.Model):
    truckstop_id = models.BigIntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=120, db_index=True)
    state = models.CharField(max_length=2, db_index=True)
    rack_id = models.BigIntegerField(null=True, blank=True)
    retail_price = models.FloatField(help_text="Raw source price; calculations use this unrounded value.")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    geocoded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["truckstop_id"]
        indexes = [models.Index(fields=["state", "city"], name="routing_fs_state_city_idx"), models.Index(fields=["latitude", "longitude"], name="routing_fs_lat_lon_idx")]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"

class GeocodeCache(models.Model):
    query = models.CharField(max_length=255, unique=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    display_name = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.query
