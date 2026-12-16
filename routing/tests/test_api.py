from unittest.mock import patch
import pytest
from rest_framework.test import APIClient
from routing.models import FuelStation

@pytest.mark.django_db
def test_invalid_request_returns_400():
    response = APIClient().post("/api/route/", {"start": "", "finish": "New York, NY"}, format="json")
    assert response.status_code == 400

@pytest.mark.django_db
def test_route_endpoint_uses_one_route_result_and_returns_fuel_stops():
    FuelStation.objects.create(truckstop_id=1, name="Cheap Stop", address="I-10", city="Testville", state="TX",
                               rack_id=1, retail_price=3.10, latitude=0.0, longitude=4.0)
    FuelStation.objects.create(truckstop_id=2, name="Next Stop", address="I-10", city="Sampletown", state="TX",
                               rack_id=2, retail_price=3.20, latitude=0.0, longitude=8.0)
    route_payload = {"distance_miles": 1200 * 1609.344, "duration": 36000,
                     "geometry": {"type": "LineString", "coordinates": [[0.0, 0.0], [10.0, 0.0]]}}
    with patch("routing.views.geocode_location", side_effect=[(0.0, 0.0), (0.0, 10.0)]), \
         patch("routing.views.get_route", return_value={"distance_miles": 1200.0,
               "duration_seconds": 36000, "geometry": route_payload["geometry"]}) as route_mock:
        response = APIClient().post("/api/route/", {"start": "Austin, TX", "finish": "El Paso, TX"}, format="json")
    assert response.status_code == 200, response.data
    assert route_mock.call_count == 1
    assert response.data["route"]["geometry"]["type"] == "LineString"
    assert len(response.data["fuel_stops"]) == 2
    assert response.data["total_gallons"] == 120.0
    assert response.data["total_fuel_cost"] > 0
