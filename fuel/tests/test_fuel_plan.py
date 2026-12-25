"""Tests for the greedy fuel plan.

Every expected number below was worked out BY HAND (shown in the comments),
not copied from the code's output.
"""

from decimal import Decimal

import pytest

from fuel.services.fuel_plan import (
    Node,
    NoFuelPlanError,
    choose_next_stop,
    drive_miles,
    gallons_to_buy,
    plan_fuel_stops,
)
from fuel.services.stations import StationOnRoute


def station(opis_id, mile, price, offset=0.0):
    return StationOnRoute(
        opis_id=opis_id,
        name=f"STATION {opis_id}",
        address="I-1, EXIT 1",
        city="Testville",
        state="TX",
        price=Decimal(price),
        lat=0.0,
        lng=0.0,
        mile_marker=mile,
        offset_miles=offset,
    )


def node(mile, price=None, offset=0.0, finish=False):
    return Node(
        mile_marker=mile,
        offset_miles=offset,
        price=None if price is None else Decimal(price),
        is_finish=finish,
    )


# --- drive_miles ---------------------------------------------------------


def test_drive_miles_counts_both_detours():
    # A at mile 100, 8 mi off the road; B at mile 590, 6 mi off.
    # 8 + (590 - 100) + 6 = 504
    a, b = node(100, "3.00", offset=8), node(590, "3.00", offset=6)
    assert drive_miles(a, b) == pytest.approx(504)


# --- choose_next_stop (Abdullah's greedy rule) -----------------------------


def test_goes_to_first_cheaper_station_buying_just_enough():
    # From $3.50: S1 ($3.00, mile 200) is the first cheaper one in range.
    nodes = [node(0, "3.50"), node(200, "3.00"), node(300, "2.50"), node(900, finish=True)]
    assert choose_next_stop(nodes, 0, 500) == (1, False)


def test_fills_up_and_goes_to_cheapest_when_nothing_is_cheaper():
    # From $2.50 nothing is cheaper; cheapest in range is S1 ($3.00).
    nodes = [node(0, "2.50"), node(200, "3.00"), node(400, "3.20"), node(900, finish=True)]
    assert choose_next_stop(nodes, 0, 500) == (1, True)


def test_same_price_is_not_cheaper():
    # S1 costs the same as here, so it's not "cheaper": fill up, go to S1.
    # (Finish at 550: out of range from here, in range from S1.)
    nodes = [node(0, "3.00"), node(100, "3.00"), node(550, finish=True)]
    assert choose_next_stop(nodes, 0, 500) == (1, True)


def test_finish_in_range_counts_as_cheapest():
    # S1 is dearer, but the finish (mile 300) is in range: go there.
    nodes = [node(0, "3.00"), node(100, "3.50"), node(300, finish=True)]
    assert choose_next_stop(nodes, 0, 500) == (2, False)


def test_station_504_miles_away_is_out_of_range():
    # 8 + 490 + 6 = 504 > 500, and the finish is even further.
    nodes = [node(100, "3.00", offset=8), node(590, "2.00", offset=6), node(700, finish=True)]
    with pytest.raises(NoFuelPlanError):
        choose_next_stop(nodes, 0, 500)


def test_skips_out_of_range_place_and_keeps_looking():
    # Bug 1 regression. S1 at mile 495 is 8 mi off the road: 503 mi away.
    # S2 at mile 496 is on the road: 496 mi away, and cheaper.
    # Stopping the search at S1 would miss S2.
    nodes = [node(0, "3.00"), node(495, "3.50", offset=8), node(496, "2.00"), node(900, finish=True)]
    assert choose_next_stop(nodes, 0, 500) == (2, False)


def test_finish_after_out_of_range_station_is_found():
    # Bug 1 regression, worst case. S1 is 503 mi away, the finish only 498.
    nodes = [node(0, "3.00"), node(495, "3.50", offset=8), node(498, finish=True)]
    assert choose_next_stop(nodes, 0, 500) == (2, False)


def test_never_fills_up_at_a_dead_end():
    # Bug 2 regression. B (mile 3, 10 mi off road) is the cheapest in range,
    # but from B: C = 10 + 492 = 502 mi, finish = 907 mi. Dead end.
    # So fill up here and go to C (495 mi away; from C the finish is 405).
    nodes = [node(0, "3.00"), node(3, "3.10", offset=10), node(495, "3.50"), node(900, finish=True)]
    assert choose_next_stop(nodes, 0, 500) == (2, True)


def test_full_trip_avoids_the_dead_end():
    # Same layout as above, through plan_fuel_stops.
    # A: fill 50 gal x $3.00 = $150, drive 495 mi -> arrive at C with 0.5 gal.
    # C: finish is 405 mi -> needs 40.5 gal, buy 40 x $3.50 = $140.
    # Total $290 for 90 gal.
    stations = [station(0, 0, "3.00"), station(1, 3, "3.10", offset=10), station(2, 495, "3.50")]
    plan = plan_fuel_stops(stations, route_miles=900)

    assert [(s.station.opis_id, round(s.gallons, 3)) for s in plan.stops] == [(0, 50), (2, 40)]
    assert plan.total_cost == Decimal("290")


# --- gallons_to_buy (Abdullah's) ------------------------------------------


def test_fill_up_tops_the_tank_to_50_gallons():
    assert gallons_to_buy(10, 300, True, 500, 10) == pytest.approx(40)


def test_buy_just_what_is_missing_for_the_next_leg():
    # 200 miles needs 20 gallons; 5 in the tank -> buy 15.
    assert gallons_to_buy(5, 200, False, 500, 10) == pytest.approx(15)


def test_buy_nothing_when_the_tank_already_has_enough():
    assert gallons_to_buy(30, 200, False, 500, 10) == 0


# --- the whole plan ------------------------------------------------------


def test_full_trip_on_the_road():
    # 900-mile trip, all stations on the road:
    #   S0 mile 0 $3.00 | S1 mile 300 $2.00 | S2 mile 600 $4.00 | S3 mile 750 $3.50
    # S0: S1 is cheaper and in range -> buy 300/10 = 30 gal x $3 = $90
    # S1: nothing cheaper in range   -> fill 50 gal x $2 = $100, go to the
    #     cheapest in range: S3 ($3.50 < S2's $4.00). Arrive with 50-45 = 5 gal
    # S3: finish in range: needs 15 gal, have 5 -> buy 10 x $3.50 = $35
    # Total $225 for 90 gal (= 900 mi / 10 mpg)
    stations = [
        station(0, 0, "3.00"),
        station(1, 300, "2.00"),
        station(2, 600, "4.00"),
        station(3, 750, "3.50"),
    ]
    plan = plan_fuel_stops(stations, route_miles=900)

    assert [(s.station.opis_id, round(s.gallons, 3)) for s in plan.stops] == [
        (0, 30),
        (1, 50),
        (3, 10),
    ]
    assert plan.total_cost == Decimal("225")
    assert plan.total_gallons == pytest.approx(90)
    assert plan.detour_miles == 0
    assert plan.detour_cost == 0


def test_detours_are_paid_for_and_reported_separately():
    # 400-mile trip. S0: mile 0, 2 mi off road, $3.00. S1: mile 200, 5 mi off, $2.00.
    # Start -> S0: 2 mi = 0.2 gal, charged at S0's $3.00
    # S0 -> S1: 2 + 200 + 5 = 207 mi; S1 cheaper -> buy 20.7 gal at S0
    #   S0 total: 20.9 gal x $3.00 = $62.70
    # S1 -> finish: 5 + 200 + 0 = 205 mi -> 20.5 gal x $2.00 = $41.00
    # Total $103.70, 41.4 gal, 414 mi; detour miles 2 + 2 + 5 + 5 = 14
    # Detour cost = 1.4 gal x (103.70 / 41.4 avg price) = $3.5068 -> $3.51
    stations = [station(0, 0, "3.00", offset=2), station(1, 200, "2.00", offset=5)]
    plan = plan_fuel_stops(stations, route_miles=400)

    assert [round(s.gallons, 3) for s in plan.stops] == [20.9, 20.5]
    assert plan.total_cost == Decimal("103.70")
    assert plan.total_miles == pytest.approx(414)
    assert plan.detour_miles == pytest.approx(14)
    assert float(plan.detour_cost) == pytest.approx(3.5068, abs=0.001)
    assert plan.route_cost + plan.detour_cost == plan.total_cost


def test_warns_when_no_station_near_the_start():
    # Nearest station is 30 mi down the road: 3 gal there + 7 gal for the
    # last 70 mi = 10 gal x $3.00 = $30. No offsets, so no detour.
    plan = plan_fuel_stops([station(0, 30, "3.00")], route_miles=100)
    assert plan.total_cost == Decimal("30")
    assert plan.detour_miles == 0
    assert len(plan.warnings) == 1


def test_impossible_trip_raises():
    # Stations at mile 0 and 600: the 600-mile gap is longer than the tank.
    with pytest.raises(NoFuelPlanError):
        plan_fuel_stops([station(0, 0, "3.00"), station(1, 600, "3.00")], route_miles=700)


def test_no_stations_raises():
    with pytest.raises(NoFuelPlanError):
        plan_fuel_stops([], route_miles=100)
