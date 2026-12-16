from types import SimpleNamespace
import pytest
from routing.services.fuel import choose_fuel_stops, FuelPlanningError


def station(identifier, price):
    return SimpleNamespace(truckstop_id=identifier, retail_price=price)


def test_greedy_selects_cheapest_reachable_station_and_computes_purchase():
    candidates = [
        {"station": station(1, 3.50), "mile": 250.0},
        {"station": station(2, 3.10), "mile": 400.0},
        {"station": station(3, 2.99), "mile": 700.0},
        {"station": station(4, 3.20), "mile": 1050.0},
    ]
    stops, gallons, cost, initial_cost = choose_fuel_stops(1300.0, candidates)
    assert [s["projected"]["station"].truckstop_id for s in stops] == [2, 3, 4]
    assert stops[0]["gallons"] == pytest.approx(30.0)  # 700 - 400 miles to next stop
    assert stops[1]["gallons"] == pytest.approx(35.0)  # 1050 - 700 miles to next stop
    assert stops[2]["gallons"] == pytest.approx(25.0)  # 1300 - 1050 miles to destination
    assert gallons == pytest.approx(130.0)
    assert initial_cost == pytest.approx(40.0 * 3.10)
    assert cost == pytest.approx(40 * 3.10 + 30 * 3.10 + 35 * 2.99 + 25 * 3.20)


def test_no_reachable_station_raises_clear_error():
    with pytest.raises(FuelPlanningError, match="No fuel station"):
        choose_fuel_stops(1200, [{"station": station(1, 3.0), "mile": 700}])


def test_destination_within_range_needs_no_stop():
    stops, gallons, cost, initial_cost = choose_fuel_stops(450, [{"station": station(1, 3.0), "mile": 10}])
    assert stops == []
    assert gallons == pytest.approx(45.0)
    assert cost == pytest.approx(135.0)
    assert initial_cost == pytest.approx(135.0)
