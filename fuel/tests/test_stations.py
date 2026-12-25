from dataclasses import dataclass
from decimal import Decimal

import pytest

from fuel.services.geo import bounding_box, haversine_miles
from fuel.services.stations import stations_near_route

# A straight road going north along longitude -90, about 69 miles per degree.
ROAD = [(30.0 + i * 0.1, -90.0) for i in range(31)]  # ~207 miles long


@dataclass
class FakeStation:
    opis_id: int
    lat: float
    lng: float
    name: str = "TEST STOP"
    address: str = "I-1, EXIT 1"
    city: str = "Testville"
    state: str = "LA"
    price: Decimal = Decimal("3.00")


def test_haversine_one_degree_of_latitude_is_about_69_miles():
    assert haversine_miles(30.0, -90.0, 31.0, -90.0) == pytest.approx(69.1, abs=0.1)


def test_bounding_box_contains_route_plus_margin():
    min_lat, max_lat, min_lng, max_lng = bounding_box(ROAD, buffer_miles=10)
    assert min_lat < 30.0 and max_lat > 33.0
    assert min_lng < -90.0 < max_lng


def test_keeps_station_near_road_and_drops_far_one():
    near = FakeStation(opis_id=1, lat=31.0, lng=-90.05)  # ~3 miles east
    far = FakeStation(opis_id=2, lat=31.0, lng=-90.5)  # ~30 miles east

    result = stations_near_route(ROAD, [near, far], buffer_miles=10)

    assert [s.opis_id for s in result] == [1]
    assert result[0].offset_miles == pytest.approx(3, abs=0.5)


def test_mile_marker_and_sorted_by_distance_along_route():
    later = FakeStation(opis_id=1, lat=32.0, lng=-90.0)  # ~138 miles along
    earlier = FakeStation(opis_id=2, lat=30.5, lng=-90.0)  # ~35 miles along

    result = stations_near_route(ROAD, [later, earlier], buffer_miles=10)

    assert [s.opis_id for s in result] == [2, 1]
    assert result[0].mile_marker == pytest.approx(34.5, abs=1.5)
    assert result[1].mile_marker == pytest.approx(138, abs=1.5)


def test_no_candidates_returns_empty_list():
    assert stations_near_route(ROAD, [], buffer_miles=10) == []
