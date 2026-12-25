"""Distance maths on the Earth's surface. Pure functions, no Django.

All points are (lat, lng) in degrees. All distances are in miles.
"""

import numpy as np

EARTH_RADIUS_MILES = 3958.8


def haversine_miles(lat1, lng1, lat2, lng2):
    """Measure the straight-line distance between two points on the Earth.

    "Straight line" means as the crow flies, following the Earth's curve. It
    works on single numbers AND on NumPy arrays, so one call can measure
    thousands of distances at once.

    Args:
        lat1, lng1: the first point, in degrees.
        lat2, lng2: the second point, in degrees.

    Returns:
        Distance in miles: one number, or an array if arrays were given.
    """
    lat1, lng1, lat2, lng2 = map(np.radians, (lat1, lng1, lat2, lng2))
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(a))


def cumulative_miles(points: list[tuple[float, float]]) -> list[float]:
    """Give every route point its "mile marker": how far it is from the start.

    Args:
        points: route points in driving order, as (lat, lng).

    Returns:
        One number per point, in miles. The first is always 0.0.
        Example: 5 miles to the second point, then 3 more -> [0.0, 5.0, 8.0].
    """
    mile_markers = [0.0]
    for i in range(1, len(points)):
        lat1, lng1 = points[i - 1]
        lat2, lng2 = points[i]
        distance = haversine_miles(lat1, lng1, lat2, lng2)
        mile_markers.append(float(mile_markers[-1] + distance))
    return mile_markers


def resample_route(points, spacing_miles: float = 1.0):
    """Keep about one route point per `spacing_miles` of road.

    OSRM returns thousands of points, one every hundred metres or so. We don't
    need that detail to find stations 10 miles away, and fewer points make the
    station search much faster.

    Args:
        points: all route points in driving order, as (lat, lng).
        spacing_miles: the smallest gap to leave between kept points.

    Returns:
        A pair (kept_points, their_mile_markers). The first and last points
        are always kept.
    """
    markers = cumulative_miles(points)
    kept_points, kept_markers = [points[0]], [markers[0]]
    for point, marker in zip(points[1:-1], markers[1:-1]):
        if marker - kept_markers[-1] >= spacing_miles:
            kept_points.append(point)
            kept_markers.append(marker)
    if len(points) > 1:
        kept_points.append(points[-1])
        kept_markers.append(markers[-1])
    return kept_points, kept_markers


def bounding_box(points, buffer_miles: float):
    """Find the rectangle that contains the whole route, plus a margin.

    1 degree of latitude is ~69 miles everywhere. 1 degree of longitude is
    ~69 * cos(latitude) miles: it shrinks towards the poles, so we use the
    latitude farthest from the equator to make sure the box is never too small.

    Args:
        points: route points, as (lat, lng).
        buffer_miles: how much wider to make the box on every side.

    Returns:
        (min_lat, max_lat, min_lng, max_lng), in degrees.
    """
    lats = [p[0] for p in points]
    lngs = [p[1] for p in points]
    lat_margin = buffer_miles / 69.0
    max_abs_lat = max(abs(min(lats)), abs(max(lats))) + lat_margin
    lng_margin = buffer_miles / (69.0 * np.cos(np.radians(max_abs_lat)))
    return (
        min(lats) - lat_margin,
        max(lats) + lat_margin,
        min(lngs) - lng_margin,
        max(lngs) + lng_margin,
    )
