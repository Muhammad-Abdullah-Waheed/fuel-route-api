"""Turning the user's text ("Chicago, IL" or "41.88,-87.63") into coordinates.

Uses only our own Place table, so a request never calls a geocoding API.
"""

import re
from dataclasses import dataclass

from fuel.models import Place

from .places import lookup_key

_LAT_LNG = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")
_CITY_STATE = re.compile(r"^\s*(.+?)\s*,\s*([A-Za-z]{2})\s*$")


class LocationNotFound(Exception):
    """The text can't be read as a location, or the town isn't in our data."""


@dataclass(frozen=True)
class Location:
    label: str  # what we show back: "Chicago, IL" or "41.8800,-87.6300"
    lat: float
    lng: float

    @property
    def coords(self) -> tuple[float, float]:
        return (self.lat, self.lng)


def resolve_location(text: str) -> Location:
    """Find the coordinates for a start or finish typed by the user.

    Args:
        text: either "City, ST" (a US town and its 2-letter state, such as
            "Chicago, IL"), or "lat,lng" (such as "41.88,-87.63").

    Returns:
        A Location with a label and (lat, lng).

    Raises:
        LocationNotFound: if the text matches neither format, the numbers are
            not valid coordinates, or the town is not in the Place table.
    """
    match = _LAT_LNG.match(text)
    if match:
        lat, lng = float(match.group(1)), float(match.group(2))
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise LocationNotFound(f"'{text}' is not a valid latitude,longitude.")
        return Location(label=f"{lat:.4f},{lng:.4f}", lat=lat, lng=lng)

    match = _CITY_STATE.match(text)
    if not match:
        raise LocationNotFound(
            f"Can't read '{text}'. Use 'City, ST' (like 'Chicago, IL') or 'lat,lng'."
        )
    city, state = match.group(1), match.group(2).upper()
    place = Place.objects.filter(state=state, lookup_key=lookup_key(city)).first()
    if place is None:
        raise LocationNotFound(f"Couldn't find '{city}, {state}' in our list of US towns.")
    return Location(label=f"{place.name}, {place.state}", lat=place.lat, lng=place.lng)
