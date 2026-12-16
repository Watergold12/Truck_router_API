import math
import requests
import threading
import time
from django.conf import settings
from django.core.cache import cache
from routing.models import GeocodeCache

class GeocodingError(Exception):
    pass

class GeocodingProviderError(Exception):
    pass

_last_nominatim_request = 0.0
_nominatim_lock = threading.Lock()

US_STATE_CODES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())


def normalize_location(value: str) -> str:
    value = " ".join(value.strip().split())
    # Avoid ambiguous city-only searches where the user has not supplied a state.
    if "," not in value:
        value = f"{value}, USA"
    elif not value.upper().endswith("USA") and not value.upper().endswith("UNITED STATES"):
        value = f"{value}, USA"
    return value


def geocode_location(location: str) -> tuple[float, float]:
    query = normalize_location(location)
    key = f"geocode:{query.casefold()}"
    cached = cache.get(key)
    if cached:
        return cached
    record = GeocodeCache.objects.filter(query__iexact=query).first()
    if record:
        coords = (record.latitude, record.longitude)
        cache.set(key, coords, settings.GEOCODE_CACHE_TTL_SECONDS)
        return coords
    # Nominatim's public endpoint is limited to about one request per second.
    # Serialize uncached requests within this process to avoid burst traffic.
    global _last_nominatim_request
    with _nominatim_lock:
        elapsed = time.monotonic() - _last_nominatim_request
        if _last_nominatim_request and elapsed < 1.1:
            time.sleep(1.1 - elapsed)
        response = requests.get(
            f"{settings.NOMINATIM_BASE_URL}/search",
            params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "us"},
            headers={"User-Agent": settings.NOMINATIM_USER_AGENT}, timeout=15,
        )
        _last_nominatim_request = time.monotonic()
    try:
        response.raise_for_status()
    except requests.RequestException as exc:
        raise GeocodingProviderError(f"Geocoding provider request failed: {exc}") from exc
    try:
        results = response.json()
    except requests.RequestException as exc:
        raise GeocodingProviderError(f"Geocoding provider returned invalid JSON: {exc}") from exc
    if not results:
        raise GeocodingError(f"Could not find a US location for '{location}'. Include city and state.")
    item = results[0]
    coords = (float(item["lat"]), float(item["lon"]))
    GeocodeCache.objects.update_or_create(query=query, defaults={"latitude": coords[0], "longitude": coords[1], "display_name": item.get("display_name", "")})
    cache.set(key, coords, settings.GEOCODE_CACHE_TTL_SECONDS)
    return coords


def haversine_miles(lat1, lon1, lat2, lon2):
    radius = 3958.7613
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))
