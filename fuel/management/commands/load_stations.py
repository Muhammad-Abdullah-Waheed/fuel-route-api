"""Load fuel stations into the database, with coordinates, in one offline step.

    python manage.py load_stations

Steps:
  1. Read the Census Gazetteer -> Place rows (US towns with lat/lng).
  2. Read the Spotter price CSV, keep only US rows, and keep ONE row per station
     (the cheapest, because the same station appears several times).
  3. Give each station its town's coordinates. Stations whose town is not
     found are skipped and counted.

Running it again is safe: it replaces the old data.
"""

import csv
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from fuel.models import FuelStation, Place
from fuel.services.places import census_name_variants, lookup_key

DATA_DIR = Path(settings.BASE_DIR) / "data"


def pick_cheapest_per_station(rows: list[dict]) -> list[dict]:
    """Keep one row per station: the one with the lowest price.

    The CSV lists some stations more than once (same OPIS ID, different
    rack or price).

    Args:
        rows: price rows, each a dict like
            {"opis_id": 20, "name": "PILOT #1243", ..., "price": Decimal("3.899")}

    Returns:
        A list with one row for each OPIS ID.
    """

    best = {}

    for row in rows:
        opis_id = row["opis_id"]
        if opis_id not in best or row["price"] < best[opis_id]["price"]:
            best[opis_id] = row

    return list(best.values())


class Command(BaseCommand):
    help = "Load fuel stations from the price CSV and geocode them by town."

    def add_arguments(self, parser):
        parser.add_argument(
            "--prices", default=DATA_DIR / "fuel-prices-for-be-assessment.csv"
        )
        parser.add_argument("--places", default=DATA_DIR / "2024_Gaz_place_national.txt")

    def handle(self, *args, **options):
        places = self.read_places(options["places"])
        rows = self.read_price_rows(options["prices"], us_states={p.state for p in places})
        stations = pick_cheapest_per_station(rows)

        # (state, lookup_key) -> Place, for O(1) lookups.
        place_index = {(p.state, p.lookup_key): p for p in places}

        to_create, skipped = [], []
        for row in stations:
            place = place_index.get((row["state"], lookup_key(row["city"])))
            if place is None:
                skipped.append(f'{row["city"]}, {row["state"]}')
                continue
            to_create.append(FuelStation(**row, lat=place.lat, lng=place.lng))

        # All-or-nothing: if anything fails, the old data stays untouched.
        with transaction.atomic():
            Place.objects.all().delete()
            FuelStation.objects.all().delete()
            Place.objects.bulk_create(places, batch_size=2000)
            FuelStation.objects.bulk_create(to_create, batch_size=2000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Places: {len(places)} | price rows (US): {len(rows)} | "
                f"unique stations: {len(stations)} | loaded: {len(to_create)} | "
                f"skipped (town not found): {len(skipped)}"
            )
        )

    @staticmethod
    def read_places(path) -> list[Place]:
        """Read US towns from the Census file.

        A town is saved under every name it might have in the price list. If two
        places share a name in one state, the one with more land area is kept.

        Args:
            path: the Census Gazetteer file (tab-separated).

        Returns:
            Place objects, not saved to the database yet.
        """
        best: dict[tuple[str, str], tuple[float, Place]] = {}
        with open(path, newline="", encoding="utf-8") as f:
            for raw in csv.DictReader(f, delimiter="\t"):
                r = {k.strip(): v.strip() for k, v in raw.items()}
                area = float(r["ALAND"])
                for variant in census_name_variants(r["NAME"]):
                    key = (r["USPS"], lookup_key(variant))
                    if key in best and best[key][0] >= area:
                        continue
                    best[key] = (
                        area,
                        Place(
                            name=variant.title(),
                            state=r["USPS"],
                            lookup_key=key[1],
                            lat=float(r["INTPTLAT"]),
                            lng=float(r["INTPTLONG"]),
                        ),
                    )
        return [place for _, place in best.values()]

    @staticmethod
    def read_price_rows(path, us_states: set[str]) -> list[dict]:
        """Read the price list, keeping only stations in the US.

        Args:
            path: Spotter's price CSV file.
            us_states: state codes to keep. Other rows (Canada) are dropped.

        Returns:
            A list of dicts with opis_id, name, address, city, state and price.
        """
        rows = []
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                state = r["State"].strip()
                if state not in us_states:
                    continue
                rows.append(
                    {
                        "opis_id": int(r["OPIS Truckstop ID"]),
                        "name": r["Truckstop Name"].strip(),
                        "address": r["Address"].strip(),
                        "city": r["City"].strip(),
                        "state": state,
                        "price": Decimal(r["Retail Price"].strip()),
                    }
                )
        return rows
