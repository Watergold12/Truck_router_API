import hashlib
import requests
import threading
import time
from django.conf import settings
from django.core.cache import cache

class RoutingError(Exception):
    pass

_last_osrm_request = 0.0
_osrm_lock = threading.Lock()


def get_route(start_coords: tuple[float, float], finish_coords: tuple[float, float], start_label: str, finish_label: str) -> dict:
    cache_key = "route:" + hashlib.sha256(f"{start_label.casefold()}|{finish_label.casefold()}".encode()).hexdigest()
    cached = cache.get(cache_key)
    if cached:
        return cached
    start_lat, start_lon = start_coords
    finish_lat, finish_lon = finish_coords
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{start_lon},{start_lat};{finish_lon},{finish_lat}"
    global _last_osrm_request
    try:
        # The public OSRM demo asks clients to stay at or below one request/second.
        with _osrm_lock:
            elapsed = time.monotonic() - _last_osrm_request
            if _last_osrm_request and elapsed < 1.1:
                time.sleep(1.1 - elapsed)
            response = requests.get(url, params={"overview": "full", "geometries": "geojson", "steps": "false"}, timeout=30)
            _last_osrm_request = time.monotonic()
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise RoutingError(f"Routing provider request failed: {exc}") from exc
    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise RoutingError("No drivable route was found between these locations.")
    route = payload["routes"][0]
    if not route.get("geometry", {}).get("coordinates") or route.get("distance", 0) <= 0:
        raise RoutingError("The routing provider returned an incomplete route.")
    result = {
        "distance_miles": route["distance"] / 1609.344,
        "geometry": route["geometry"],
        "duration_seconds": route.get("duration"),
    }
    cache.set(cache_key, result, settings.ROUTE_CACHE_TTL_SECONDS)
    return result
