import pytest
import requests

from fuel.services.routing import (
    OSRMClient,
    RoutingError,
    parse_osrm_response,
)

# A tiny, hand-made OSRM answer: 3 points, 160,934.4 m (= 100 miles).
FAKE_OSRM_JSON = {
    "code": "Ok",
    "routes": [
        {
            "distance": 160934.4,
            "geometry": {
                "type": "LineString",
                "coordinates": [[-87.6, 41.8], [-87.7, 41.5], [-87.8, 41.2]],
            },
        }
    ],
}


class FakeResponse:
    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code

    def json(self):
        return self._data


class FakeSession:
    """Stands in for requests.Session: records calls, never uses the network."""

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        if self.error:
            raise self.error
        return self.response


def test_parse_flips_lng_lat_to_lat_lng():
    route = parse_osrm_response(FAKE_OSRM_JSON)
    assert route.points[0] == (41.8, -87.6)
    assert len(route.points) == 3


def test_parse_converts_distance_to_miles():
    route = parse_osrm_response(FAKE_OSRM_JSON)
    assert route.distance_miles == pytest.approx(100)


def test_parse_raises_when_osrm_finds_no_route():
    with pytest.raises(RoutingError):
        parse_osrm_response({"code": "NoRoute", "message": "Impossible route"})


def test_client_makes_exactly_one_call_with_lng_lat_order():
    session = FakeSession(response=FakeResponse(FAKE_OSRM_JSON))
    client = OSRMClient("https://osrm.example", session=session)

    client.get_route(start=(41.8, -87.6), finish=(41.2, -87.8))

    assert len(session.calls) == 1
    assert "/route/v1/driving/-87.6,41.8;-87.8,41.2" in session.calls[0]


def test_client_wraps_network_errors():
    session = FakeSession(error=requests.ConnectionError("down"))
    client = OSRMClient("https://osrm.example", session=session)

    with pytest.raises(RoutingError):
        client.get_route((41.8, -87.6), (41.2, -87.8))
