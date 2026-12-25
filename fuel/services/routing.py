"""Getting a driving route from OSRM, with exactly ONE HTTP call.

Split in two on purpose:
  * parse_osrm_response(): a pure function (JSON in, Route out). Tests feed it
    a small fake JSON, with no internet needed.
  * OSRMClient.get_route(): the only code that touches the network. Tests pass
    it a fake `session`, so no real request is ever made.
"""

from dataclasses import dataclass

import requests

METERS_PER_MILE = 1609.344

LatLng = tuple[float, float]  # (latitude, longitude)


class RoutingError(Exception):
    """OSRM could not give us a route (bad input, no road, server down...)."""


@dataclass(frozen=True)
class Route:
    distance_miles: float
    # Points along the road in driving order, as (lat, lng).
    points: list[LatLng]
    # The same line as GeoJSON, ready to draw on a map.
    geometry: dict


def meters_to_miles(meters: float) -> float:
    """Convert metres to miles, because OSRM measures distance in metres.

    Args:
        meters: a distance in metres.

    Returns:
        The same distance in miles. Example: 1609.344 -> 1.0.
    """
    return meters / METERS_PER_MILE
    


def parse_osrm_response(data: dict) -> Route:
    """Turn OSRM's JSON answer into a Route.

    Watch out: GeoJSON stores points as [longitude, latitude] (x, y), the
    opposite of the usual (lat, lng). We flip them here, once, so the rest of
    our code always uses (lat, lng).

    Args:
        data: the JSON from OSRM, already loaded as a dict.

    Returns:
        A Route with the distance in miles, the points and the map line.

    Raises:
        RoutingError: if OSRM reported an error or found no route.
    """
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(data.get("message") or f"OSRM error: {data.get('code')}")

    route = data["routes"][0]
    geometry = route["geometry"]
    points = [(lat, lng) for lng, lat in geometry["coordinates"]]
    return Route(
        distance_miles=meters_to_miles(route["distance"]),
        points=points,
        geometry=geometry,
    )


class OSRMClient:
    def __init__(self, base_url: str, timeout: float = 10, session=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        # A requests.Session reuses the connection. Tests swap in a fake.
        self.session = session or requests.Session()

    def get_route(self, start: LatLng, finish: LatLng) -> Route:
        """Ask OSRM for the driving route, with one HTTP call.

        Args:
            start: where the trip begins, as (lat, lng).
            finish: where the trip ends, as (lat, lng).

        Returns:
            A Route with the full road line.

        Raises:
            RoutingError: if OSRM can't be reached, or its answer can't be used.
        """
        coords = f"{start[1]},{start[0]};{finish[1]},{finish[0]}"  # lng,lat!
        url = f"{self.base_url}/route/v1/driving/{coords}"
        params = {"overview": "full", "geometries": "geojson", "steps": "false"}
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise RoutingError(f"Could not reach the routing service: {exc}") from exc

        try:
            data = response.json()
        except ValueError as exc:
            raise RoutingError(
                f"Routing service returned non-JSON (HTTP {response.status_code})"
            ) from exc
        return parse_osrm_response(data)
