# Postman demo

1. Start Django: `python manage.py runserver`.
2. Create a `POST` request to `http://127.0.0.1:8000/api/route/`.
3. Set `Content-Type: application/json`.
4. Use this body:

```json
{
  "start": "Los Angeles, CA",
  "finish": "New York, NY"
}
```

5. Show `route.distance_miles`, `route.geometry`, the multiple `fuel_stops`, and `total_fuel_cost` in the JSON response.
6. Mention that the first request may geocode the endpoints and call OSRM; repeat requests use cached geocodes and route data.
