import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from routing.models import FuelStation
from routing.services.geo import US_STATE_CODES


def clean(value):
    return " ".join(str(value or "").strip().split())


def normalize_name(value):
    return clean(value).title()

class Command(BaseCommand):
    help = "Import and normalize the supplied fuel-price CSV."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", nargs="?", default="data/fuel-prices.csv")
        parser.add_argument("--replace", action="store_true", help="Delete existing stations before importing.")

    def handle(self, *args, **options):
        path = Path(options["csv_path"]).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        if not path.exists():
            raise CommandError(f"CSV file not found: {path}")
        required = {"OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State", "Rack ID", "Retail Price"}
        deduped = {}
        stats = {"rows": 0, "missing": 0, "non_us": 0, "invalid_price": 0}
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not required.issubset(reader.fieldnames or []):
                raise CommandError(f"CSV must contain columns: {', '.join(sorted(required))}")
            for row in reader:
                stats["rows"] += 1
                city, state = clean(row["City"]), clean(row["State"]).upper()
                raw_price = clean(row["Retail Price"])
                if not city or state not in US_STATE_CODES or not raw_price:
                    stats["missing"] += 1
                    if state and state not in US_STATE_CODES:
                        stats["non_us"] += 1
                    continue
                try:
                    price = Decimal(raw_price)
                    if not price.is_finite() or price <= 0:
                        raise InvalidOperation
                except InvalidOperation:
                    stats["invalid_price"] += 1
                    continue
                try:
                    truckstop_id = int(row["OPIS Truckstop ID"])
                except (TypeError, ValueError):
                    stats["missing"] += 1
                    continue
                item = {
                    "truckstop_id": truckstop_id,
                    "name": normalize_name(row["Truckstop Name"]),
                    "address": clean(row["Address"]),
                    "city": city.title(),
                    "state": state,
                    "rack_id": int(row["Rack ID"]) if clean(row["Rack ID"]) else None,
                    "retail_price": float(price),
                }
                existing = deduped.get(truckstop_id)
                # Duplicate-ID rule: retain the cheapest observed price. Ties are
                # stable (the first source row wins), preserving its metadata.
                if existing is None or item["retail_price"] < existing["retail_price"]:
                    deduped[truckstop_id] = item
        with transaction.atomic():
            if options["replace"]:
                FuelStation.objects.all().delete()
            for item in deduped.values():
                FuelStation.objects.update_or_create(truckstop_id=item.pop("truckstop_id"), defaults=item)
        self.stdout.write(self.style.SUCCESS(
            f"Imported {len(deduped)} US stations from {stats['rows']} rows. "
            f"Skipped missing/invalid/non-US rows: {stats['missing']} (non-US={stats['non_us']}, invalid_price={stats['invalid_price']})."
        ))
        self.stdout.write("Duplicate IDs are resolved by retaining the lowest retail price.")
