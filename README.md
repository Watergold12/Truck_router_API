# Fuel-Optimized Route Planner API

A Django REST API that returns a US driving route, fuel stops selected by a cost-aware greedy heuristic, and estimated fuel spend. Fuel prices come from the supplied assessment CSV.

## Stack and providers

- Python 3.12+
- Django 6.1.4 and Django REST Framework
- SQLite for the assessment-sized dataset
- OSRM public routing demo (`router.project-osrm.org`) for one route request
- OpenStreetMap Nominatim for user-entered start/end locations (cached)
- US Census 2026 Gazetteer place-centroid file for one-time station coordinate assignment

Django 6.1.4 is the latest stable release at the time this project was prepared. OSRM's public demo is best-effort, restricted to reasonable non-commercial use, and should not be treated as a production SLA. For production, deploy a self-hosted OSRM instance or use a provider with an appropriate service agreement. Nominatim must be used with a descriptive User-Agent and within its usage policy. This app uses it only for user-triggered start/finish lookups, caches results, and serializes uncached requests at roughly one request per second; it does not use Nominatim for systematic station-city bulk geocoding. The station dataset is matched locally against the Census Gazetteer instead.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit NOMINATIM_USER_AGENT with a real contact address.
python manage.py migrate
python manage.py load_fuel_prices data/fuel-prices.csv --replace
```

The loader imports the 50 US states and DC only. The provided CSV has 8,151 rows, 6,738 unique truck-stop IDs, no blank rows, and no missing required fields. It also contains Canadian province codes; those rows are excluded because the assignment is US-only.

### Duplicate policy

`OPIS Truckstop ID` is unique in the database. When the CSV contains multiple rows for the same ID, the loader retains the row with the **lowest observed Retail Price**; ties retain the first row. This makes the choice deterministic and cost-favorable. The source data has repeated IDs but the duplicate IDs observed refer to the same city/state. Prices are stored unrounded for calculations and rounded to three decimals only in the API response.

### Geocode stations once

```bash
python manage.py geocode_stations
```

There are 3,808 unique US city/state pairs after filtering (4,275 across the full file before filtering). The command downloads the official [2026 US Census Gazetteer place file](https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_place_national.zip) once, matches city/state pairs locally, caches successful matches in `GeocodeCache`, and assigns the same city-level coordinate to stations in that city/state. This avoids thousands of individual geocoding API calls. To test a small sample first:

```bash
python manage.py geocode_stations --limit 10
```

The Census Gazetteer covers incorporated places and census-designated places. Unmatched names are left un-geocoded rather than silently assigned a wrong coordinate; inspect the command summary and add verified aliases/coordinates if needed. The Census coordinates are representative place centroids, not the actual truck-stop exits.

**Accuracy trade-off:** the CSV contains highway-exit descriptions rather than reliable street addresses and has no coordinates. City/state geocoding is deliberately used to reduce external calls; it places all stations in a city at the same city-level point. The API filters candidate stations by distance from the route corridor, so these recommendations are approximate rather than turn-by-turn exit-level directions.

## Run the API

```bash
python manage.py runserver
```

`POST http://127.0.0.1:8000/api/route/`

Open `http://127.0.0.1:8000/api/route/map/` for the Leaflet map demo. It calls the same JSON endpoint and displays the route and recommended fuel stops.

```json
{
  "start": "Los Angeles, CA",
  "finish": "New York, NY"
}
```

The response includes:

- `route.distance_miles`, `route.duration_seconds`, and a GeoJSON `LineString` geometry (`[longitude, latitude]` coordinates).
- `fuel_stops`, including each station's price, coordinates, route mileage, off-route distance, gallons, and estimated cost.
- `total_gallons` (all route fuel consumption) and `total_fuel_cost` (estimated cost for all route fuel consumption).
- `assumptions`, including the greedy selection method and route corridor width.

Abbreviated response shape (the real response contains the complete route coordinate array and selected station details):

```json
{
  "route": {
    "distance_miles": 2789.4,
    "geometry": {"type": "LineString", "coordinates": [[-118.24, 34.05], [-117.16, 32.72]]},
    "duration_seconds": 145000
  },
  "fuel_stops": [
    {
      "truckstop_id": 123,
      "name": "Example Travel Center",
      "city": "Example City",
      "state": "AZ",
      "price_per_gallon": 3.125,
      "location": {"latitude": 33.4, "longitude": -112.1},
      "miles_from_start": 420.0,
      "off_route_miles": 4.2,
      "gallons": 42.0,
      "cost": 131.25
    }
  ],
  "total_gallons": 278.94,
  "total_fuel_cost": 871.69,
  "initial_tank_fuel_cost_estimate": 131.25
}
```

Values above are illustrative and are not a live route result.

## Algorithm and assumptions

1. Geocode start and finish with Nominatim. Results are persisted in `GeocodeCache` and Django's cache. Station coordinates are assigned separately from the Census Gazetteer.
2. Request one full-geometry driving route from OSRM. The route is cached by normalized start/finish labels.
3. Project geocoded stations onto the nearest route vertex and retain those within the configured 20-mile route corridor.
4. Assume a full tank at the start, 500-mile maximum range, and 10 MPG. While the destination is more than 500 route miles away, choose the lowest-price station reachable within the next 500 route miles. At that stop, buy enough fuel to cover the next leg (to the next selected stop or destination).
5. Sum the fuel bought at selected stops. The vehicle starts with a full tank. For a complete trip-cost estimate, the API prices the initial leg at the first recommended station’s price (or the cheapest station in the route corridor when no stop is needed), then prices each later leg at the station where that leg begins. `initial_tank_fuel_cost_estimate` identifies the imputed first-leg cost. Per-stop `gallons` and `cost` represent the amount bought at that stop for the following leg; the initial tank leg is separately estimated. This is an estimate of total fuel consumed over the trip, not a literal record of when cash changes hands.

The station choice is a **greedy heuristic**, not a globally optimal solution. It does not solve a full constrained shortest-path optimization problem, account for real-time price freshness, model station access roads, or account for vehicle-specific fuel capacity/reserve. A production-grade optimizer would use exact station coordinates and a graph/optimization model.

## Performance

- One routing API request on a cache miss.
- Up to two geocoding requests on a cache miss; normally zero after the locations have been seen.
- Station coordinates are assigned in a separate one-time local Gazetteer-matching command and never geocoded inside the route endpoint.
- Route and geocode responses use Django's local-memory cache by default. For multi-worker deployment, configure a shared cache backend such as Redis.
- Candidate stations are loaded from the local database; no third-party station lookup is made per request.

## Tests

```bash
pytest
```

Tests cover greedy stop selection, range failure, short routes, CSV normalization/deduplication, and invalid API input. The route endpoint integration test mocks endpoint geocoding and the OSRM response so it does not depend on external services.

## Example error responses

- `400`: invalid request or location not found in the USA.
- `422`: no reachable fuel station in the next 500 route miles.
- `502`: routing provider failed or could not find a drivable route.

## Attribution

Route data and map tiles are based on OpenStreetMap contributors via OSRM and Leaflet/OpenStreetMap tiles. User-entered start/end geocoding uses OpenStreetMap Nominatim; station city centroids come from the US Census Gazetteer. Follow the respective attribution and usage policies when displaying or deploying results.
