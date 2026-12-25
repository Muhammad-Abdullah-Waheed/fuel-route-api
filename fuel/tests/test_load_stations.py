from decimal import Decimal

from fuel.management.commands.load_stations import pick_cheapest_per_station


def test_pick_cheapest_per_station():
    rows = [
        {"opis_id": 1, "price": Decimal("3.899")},
        {"opis_id": 1, "price": Decimal("3.799")},
        {"opis_id": 1, "price": Decimal("3.950")},
        {"opis_id": 2, "price": Decimal("4.000")},
    ]
    result = pick_cheapest_per_station(rows)
    best_ids_vals = {row["opis_id"]: row["price"] for row in result}
    assert len(result) == 2 and best_ids_vals == {
        1: Decimal("3.799"),
        2: Decimal("4.000"),
    }


def test_empty_list_returns_empty_list():
    assert pick_cheapest_per_station([]) == []
