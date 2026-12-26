"""Tests for POST /api/route/. OSRM is faked, so no test uses the network."""

from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from fuel.models import FuelStation, Place
from fuel.services.routing import OSRMClient, Route, RoutingError

URL = "/api/route/"
TRIP = {"start": "Southtown, LA", "finish": "Northtown, LA"}

# A straight road going north, from (30, -90) to (32, -90).
POINTS = [(30.0 + i * 0.1, -90.0) for i in range(21)]
ROUTE = Route(
    distance_miles=138.0,
    points=POINTS,
    geometry={"type": "LineString", "coordinates": [[lng, lat] for lat, lng in POINTS]},
)


@pytest.fixture
def towns(db):
    Place.objects.create(name="Southtown", state="LA", lookup_key="southtown", lat=30.0, lng=-90.0)
    Place.objects.create(name="Northtown", state="LA", lookup_key="northtown", lat=32.0, lng=-90.0)


@pytest.fixture
def station(towns):
    return FuelStation.objects.create(
        opis_id=1, name="TEST STOP", address="I-1, EXIT 1", city="Southtown",
        state="LA", price=Decimal("3.00"), lat=30.0, lng=-90.0,
    )


@pytest.fixture
def osrm_calls(monkeypatch):
    """Replace the OSRM call with a fixed route, and record every call."""
    calls = []

    def fake_get_route(self, start, finish):
        calls.append((start, finish))
        return ROUTE

    monkeypatch.setattr(OSRMClient, "get_route", fake_get_route)
    return calls


def post(body):
    return APIClient().post(URL, body, format="json")


def test_returns_route_stops_and_cost(station, osrm_calls):
    response = post(TRIP)

    assert response.status_code == 200
    data = response.json()
    # 138 miles at 10 mpg = 13.8 gallons, at $3.00 = $41.40.
    assert data["distance_miles"] == 138.0
    assert data["costs"] == {"route_cost": 41.4, "detour_cost": 0.0, "total_cost": 41.4}
    assert [stop["name"] for stop in data["fuel_stops"]] == ["TEST STOP"]
    assert data["fuel_stops"][0]["gallons"] == 13.8
    # The map has the route line, then one point per stop.
    assert [f["geometry"]["type"] for f in data["map"]["features"]] == ["LineString", "Point"]


def test_calls_osrm_exactly_once(station, osrm_calls):
    post(TRIP)
    assert osrm_calls == [((30.0, -90.0), (32.0, -90.0))]


def test_missing_finish_is_400(osrm_calls):
    response = post({"start": "Southtown, LA"})
    assert response.status_code == 400
    assert "finish" in response.json()
    assert osrm_calls == []


def test_unknown_town_is_400_and_skips_osrm(towns, osrm_calls):
    response = post({"start": "Faketown, LA", "finish": "Northtown, LA"})
    assert response.status_code == 400
    assert "Faketown" in response.json()["error"]
    assert osrm_calls == []


def test_no_stations_near_route_is_422(towns, osrm_calls):
    response = post(TRIP)
    assert response.status_code == 422
    assert "error" in response.json()


def test_routing_failure_is_502(station, monkeypatch):
    def broken_get_route(self, start, finish):
        raise RoutingError("Could not reach the routing service")

    monkeypatch.setattr(OSRMClient, "get_route", broken_get_route)
    response = post(TRIP)
    assert response.status_code == 502
    assert response.json() == {"error": "Could not reach the routing service"}
