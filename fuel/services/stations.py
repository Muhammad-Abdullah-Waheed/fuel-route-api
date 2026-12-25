"""Finding the fuel stations that are close to the route.

Three steps, cheapest first:
  1. Box filter (database): only stations inside a rectangle around the
     route. One indexed SQL query drops most of the ~6,300 stations.
  2. Fewer route points: about one per mile instead of ~10,000.
  3. NumPy distance grid: every remaining station x every route point,
     computed in chunks so memory stays small. Keep stations within
     the buffer, and give each one the mile marker of its nearest point.
"""

from dataclasses import dataclass
from decimal import Decimal

import numpy as np

from fuel.models import FuelStation

from .geo import bounding_box, haversine_miles, resample_route

# Stations per chunk: 500 stations x ~3,000 points = 1.5M distances (~12 MB).
_CHUNK = 500


@dataclass(frozen=True)
class StationOnRoute:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    price: Decimal
    lat: float
    lng: float
    mile_marker: float  # how far along the route the station is
    offset_miles: float  # how far the station is from the road


def candidate_stations(points, buffer_miles: float) -> list[FuelStation]:
    """Step 1: one database query for stations inside the route's box."""
    min_lat, max_lat, min_lng, max_lng = bounding_box(points, buffer_miles)
    return list(
        FuelStation.objects.filter(
            lat__range=(min_lat, max_lat), lng__range=(min_lng, max_lng)
        )
    )


def stations_near_route(
    points, candidates, buffer_miles: float, spacing_miles: float = 1.0
) -> list[StationOnRoute]:
    """Steps 2 and 3. Pure function: give it points and stations, get back
    the stations within `buffer_miles` of the road, sorted by mile marker.

    `candidates` can be any objects with opis_id, name, address, city,
    state, price, lat and lng (model instances in the app, simple
    objects in tests).
    """
    if not candidates or not points:
        return []

    route_points, markers = resample_route(points, spacing_miles)
    route_lat = np.array([p[0] for p in route_points])
    route_lng = np.array([p[1] for p in route_points])
    markers = np.array(markers)

    found = []
    for start in range(0, len(candidates), _CHUNK):
        chunk = candidates[start : start + _CHUNK]
        st_lat = np.array([s.lat for s in chunk])[:, None]  # column
        st_lng = np.array([s.lng for s in chunk])[:, None]
        # Broadcasting: (stations x 1) against (route points) -> a full grid.
        dist = haversine_miles(st_lat, st_lng, route_lat, route_lng)
        nearest = dist.argmin(axis=1)  # index of the closest route point
        offset = dist[np.arange(len(chunk)), nearest]
        for station, idx, off in zip(chunk, nearest, offset):
            if off <= buffer_miles:
                found.append(
                    StationOnRoute(
                        opis_id=station.opis_id,
                        name=station.name,
                        address=station.address,
                        city=station.city,
                        state=station.state,
                        price=station.price,
                        lat=station.lat,
                        lng=station.lng,
                        mile_marker=float(markers[idx]),
                        offset_miles=float(off),
                    )
                )

    found.sort(key=lambda s: s.mile_marker)
    return found
