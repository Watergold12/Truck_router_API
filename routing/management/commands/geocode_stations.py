import csv
import io
import re
import zipfile
from pathlib import Path
import requests
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from routing.models import FuelStation, GeocodeCache

GAZETTEER_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_place_national.zip"
SUFFIXES = re.compile(r"\s+(city|town|village|borough|municipality|cdp)$", re.IGNORECASE)


def normalize_place(value):
    value = " ".join((value or "").strip().casefold().split())
    value = value.replace("’", "'")
    return re.sub(r"[^a-z0-9\s]", "", value)


def place_key_variants(value, state):
    raw = normalize_place(value)
    without_designator = SUFFIXES.sub("", raw)
    return [(raw, state.upper()), (without_designator, state.upper())]


def read_gazetteer(path=None, url=GAZETTEER_URL):
    if path:
        raw = Path(path).read_bytes()
    else:
        response = requests.get(url, timeout=90)
        response.raise_for_status()
        raw = response.content
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            member = next(name for name in archive.namelist() if name.lower().endswith(".txt") and "place" in name.lower())
            content = archive.read(member).decode("utf-8-sig")
    except (zipfile.BadZipFile, StopIteration, UnicodeDecodeError) as exc:
        raise CommandError(f"Could not read a Census Gazetteer ZIP file: {exc}") from exc
    places = {}
    reader = csv.DictReader(io.StringIO(content), delimiter="|")
    required = {"NAME", "USPS", "INTPTLAT", "INTPTLONG"}
    if not required.issubset(reader.fieldnames or []):
        raise CommandError(f"Gazetteer is missing required columns: {', '.join(sorted(required))}")
    for row in reader:
        try:
            coords = (float(row["INTPTLAT"]), float(row["INTPTLONG"]))
            for key in place_key_variants(row["NAME"], row["USPS"]):
                places[key] = coords
        except (TypeError, ValueError):
            continue
    return places


class Command(BaseCommand):
    help = "Assign city-level coordinates from the US Census Gazetteer (no per-station API calls)."

    def add_arguments(self, parser):
        parser.add_argument("--gazetteer-file", help="Use a previously downloaded Census Gazetteer ZIP.")
        parser.add_argument("--gazetteer-url", default=GAZETTEER_URL)
        parser.add_argument("--limit", type=int, default=0, help="Limit city/state pairs for a quick test.")
        parser.add_argument("--force", action="store_true", help="Reassign coordinates even for stations already geocoded.")

    def handle(self, *args, **options):
        try:
            places = read_gazetteer(options["gazetteer_file"], options["gazetteer_url"])
        except requests.RequestException as exc:
            raise CommandError(f"Census Gazetteer download failed: {exc}") from exc
        queryset = FuelStation.objects.all()
        if not options["force"]:
            queryset = queryset.filter(latitude__isnull=True)
        pairs = list(queryset.values_list("city", "state").distinct().order_by("state", "city"))
        if options["limit"]:
            pairs = pairs[:options["limit"]]
        matched = unmatched = 0
        now = timezone.now()
        self.stdout.write(f"Matching {len(pairs)} unique city/state pairs against the US Census Gazetteer.")
        for city, state in pairs:
            coords = next((places[key] for key in place_key_variants(city, state) if key in places), None)
            if not coords:
                unmatched += 1
                continue
            lat, lon = coords
            query = f"{city}, {state}, USA"
            with transaction.atomic():
                FuelStation.objects.filter(city=city, state=state).update(latitude=lat, longitude=lon, geocoded_at=now)
                GeocodeCache.objects.update_or_create(query=query, defaults={
                    "latitude": lat, "longitude": lon, "display_name": "US Census Gazetteer 2026 place centroid"
                })
            matched += 1
        self.stdout.write(self.style.SUCCESS(
            f"Station coordinates assigned: {matched}; unmatched city/state pairs: {unmatched}."
        ))
        if unmatched:
            self.stdout.write(self.style.WARNING(
                "Unmatched places remain without coordinates and cannot be selected as fuel stops. "
                "Review spelling/municipality aliases or add a verified coordinate override."
            ))
