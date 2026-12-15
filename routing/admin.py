from django.contrib import admin
from routing.models import FuelStation, GeocodeCache

@admin.register(FuelStation)
class FuelStationAdmin(admin.ModelAdmin):
    list_display = ("truckstop_id", "name", "city", "state", "retail_price", "latitude", "longitude")
    search_fields = ("name", "city", "state", "truckstop_id")
    list_filter = ("state",)

@admin.register(GeocodeCache)
class GeocodeCacheAdmin(admin.ModelAdmin):
    list_display = ("query", "latitude", "longitude", "created_at")
