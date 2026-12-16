from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.views.generic import TemplateView
import math
from django.conf import settings
from routing.models import FuelStation
from routing.serializers import RouteRequestSerializer
from routing.services.geo import GeocodingError, GeocodingProviderError, geocode_location, US_STATE_CODES
from routing.services.routing import RoutingError, get_route
from routing.services.fuel import FuelPlanningError, choose_fuel_stops, project_stations_to_route

class RouteAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({"error": "Invalid request", "details": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        start = serializer.validated_data["start"]
        finish = serializer.validated_data["finish"]
        try:
            start_coords = geocode_location(start)
            finish_coords = geocode_location(finish)
            route = get_route(start_coords, finish_coords, start, finish)
        except GeocodingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except GeocodingProviderError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        coordinates = route["geometry"]["coordinates"]
        latitudes = [point[1] for point in coordinates]
        longitudes = [point[0] for point in coordinates]
        lat_padding = settings.FUEL_STATION_CORRIDOR_MILES / 69.0
        max_abs_lat = min(85.0, max(abs(min(latitudes)), abs(max(latitudes))))
        lon_padding = settings.FUEL_STATION_CORRIDOR_MILES / (69.0 * max(0.087, math.cos(math.radians(max_abs_lat))))
        candidates = FuelStation.objects.filter(
            latitude__isnull=False, longitude__isnull=False, state__in=US_STATE_CODES,
            latitude__range=(min(latitudes) - lat_padding, max(latitudes) + lat_padding),
            longitude__range=(min(longitudes) - lon_padding, max(longitudes) + lon_padding),
        )
        projected = project_stations_to_route(candidates, coordinates, route["distance_miles"], settings.FUEL_STATION_CORRIDOR_MILES)
        try:
            stops, total_gallons, total_cost, initial_leg_cost = choose_fuel_stops(route["distance_miles"], projected)
        except FuelPlanningError as exc:
            return Response({"error": str(exc), "route_distance_miles": round(route["distance_miles"], 2)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        fuel_stops = []
        for stop in stops:
            projected_station = stop["projected"]
            station = projected_station["station"]
            fuel_stops.append({
                "truckstop_id": station.truckstop_id,
                "name": station.name,
                "address": station.address,
                "city": station.city,
                "state": station.state,
                "price_per_gallon": round(station.retail_price, 3),
                "location": {"latitude": station.latitude, "longitude": station.longitude},
                "miles_from_start": round(stop["miles_from_start"], 2),
                "off_route_miles": round(projected_station["off_route_miles"], 2),
                "gallons": round(stop["gallons"], 3),
                "cost": round(stop["cost"], 2),
            })
        return Response({
            "route": {"distance_miles": round(route["distance_miles"], 2), "geometry": route["geometry"], "duration_seconds": route["duration_seconds"]},
            "fuel_stops": fuel_stops,
            "total_gallons": round(total_gallons, 3),
            "total_fuel_cost": round(total_cost, 2),
            "initial_tank_fuel_cost_estimate": round(initial_leg_cost, 2),
            "assumptions": {"mpg": 10, "maximum_range_miles": 500, "starts_with_full_tank": True,
                            "selection_method": "greedy_lowest_price_within_next_500_route_miles",
                            "fuel_station_corridor_miles": settings.FUEL_STATION_CORRIDOR_MILES,
                            "fuel_price_source": "provided CSV; lowest price retained per truckstop ID"},
        })


class RouteMapView(TemplateView):
    template_name = "routing/map.html"
