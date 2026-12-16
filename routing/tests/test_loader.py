import csv
from django.core.management import call_command
from routing.models import FuelStation


def test_loader_dedupes_to_lowest_price_and_excludes_canada(tmp_path, db):
    path = tmp_path / "prices.csv"
    fields = ["OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State", "Rack ID", "Retail Price"]
    rows = [
        ["1", "  PILOT   TRAVEL CENTER ", "I-10 EXIT 1", "  Phoenix ", "AZ", "1", "3.500"],
        ["1", "Pilot Travel Center", "I-10 EXIT 1", "Phoenix", "AZ", "1", "3.200"],
        ["2", "Canada Stop", "HWY 1", "Toronto", "ON", "2", "3.100"],
    ]
    with path.open("w", newline="") as f:
        writer = csv.writer(f); writer.writerow(fields); writer.writerows(rows)
    call_command("load_fuel_prices", str(path), "--replace", verbosity=0)
    assert FuelStation.objects.count() == 1
    station = FuelStation.objects.get()
    assert station.truckstop_id == 1
    assert station.retail_price == 3.2
    assert station.city == "Phoenix"
