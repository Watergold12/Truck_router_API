import math
import numpy as np
from routing.models import FuelStation
from routing.services.geo import haversine_miles

MILES_PER_GALLON = 10.0
MAX_RANGE_MILES = 500.0

class FuelPlanningError(Exception):
    pass


def _route_cumulative_miles(coords):
    cumulative = [0.0]
    for (lon1, lat1), (lon2, lat2) in zip(coords, coords[1:]):
        cumulative.append(cumulative[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return np.asarray(cumulative, dtype=float)


def project_stations_to_route(stations, coordinates, route_distance_miles, corridor_miles=20.0):
    """Project each city-level station coordinate to its nearest route vertex.

    The route is represented by OSRM's full GeoJSON polyline. Nearest-vertex
    projection is intentionally lightweight and city-level geocoding is an
    explicit accuracy trade-off for this assessment.
    """
    if not coordinates:
        return []
    route_lons = np.asarray([p[0] for p in coordinates], dtype=float)
    route_lats = np.asarray([p[1] for p in coordinates], dtype=float)
    cumulative = _route_cumulative_miles(coordinates)
    if cumulative[-1] > 0:
        cumulative *= route_distance_miles / cumulative[-1]
    projected = []
    for station in stations:
        if station.latitude is None or station.longitude is None:
            continue
        # Equirectangular approximation is sufficient for selecting the nearest
        # vertex from the route's bounded US geography; final distance uses haversine.
        mean_lat = math.radians(station.latitude)
        dx = (route_lons - station.longitude) * math.cos(mean_lat)
        dy = route_lats - station.latitude
        distances = np.sqrt(dx * dx + dy * dy) * 69.0
        index = int(np.argmin(distances))
        distance_from_route = haversine_miles(station.latitude, station.longitude, route_lats[index], route_lons[index])
        if distance_from_route <= corridor_miles:
            projected.append({"station": station, "mile": float(cumulative[index]), "off_route_miles": distance_from_route})
    return projected


def choose_fuel_stops(route_distance_miles, projected_stations, max_range=MAX_RANGE_MILES, mpg=MILES_PER_GALLON):
    """Greedy heuristic: cheapest reachable station within the next full-tank range.

    Starts with a full tank. At each selected station, buys enough fuel to cover
    the next leg. The first leg is already in the starting tank; to estimate the
    *whole-trip* fuel spend, its consumed gallons are priced at the first chosen
    station's price (or the cheapest route-corridor price on a short route).
    """
    if route_distance_miles <= 0:
        raise FuelPlanningError("Route distance must be positive.")
    current_mile = 0.0
    remaining = route_distance_miles
    stops = []
    available = list(projected_stations)
    while remaining > max_range:
        reachable = [p for p in available if current_mile + 1.0 < p["mile"] <= current_mile + max_range]
        if not reachable:
            raise FuelPlanningError(
                f"No fuel station was found within {max_range:.0f} miles of route mile {current_mile:.1f}. "
                "Try a different route or geocode more stations."
            )
        chosen = min(reachable, key=lambda p: (p["station"].retail_price, p["mile"]))
        stops.append({"projected": chosen, "miles_from_start": chosen["mile"]})
        available.remove(chosen)
        current_mile = chosen["mile"]
        remaining = route_distance_miles - current_mile

    # Each stop buys enough to reach the next stop/destination.
    for index, stop in enumerate(stops):
        next_mile = stops[index + 1]["miles_from_start"] if index + 1 < len(stops) else route_distance_miles
        leg_miles = next_mile - stop["miles_from_start"]
        gallons = leg_miles / mpg
        station = stop["projected"]["station"]
        stop.update({"gallons": gallons, "cost": gallons * station.retail_price, "leg_miles": leg_miles})

    total_gallons = route_distance_miles / mpg
    if stops:
        initial_price = stops[0]["projected"]["station"].retail_price
    elif projected_stations:
        initial_price = min(projected_stations, key=lambda p: p["station"].retail_price)["station"].retail_price
    else:
        raise FuelPlanningError("No geocoded fuel-price stations were found near this route.")
    initial_leg_miles = stops[0]["miles_from_start"] if stops else route_distance_miles
    initial_leg_cost = (initial_leg_miles / mpg) * initial_price
    total_cost = initial_leg_cost + sum(s["cost"] for s in stops)
    return stops, total_gallons, total_cost, initial_leg_cost
