"""The shape of the API's input and output."""

from decimal import Decimal

from rest_framework import serializers

from .services.fuel_plan import FuelPlan, round_money
from .services.geocode import Location
from .services.routing import Route


class RouteRequestSerializer(serializers.Serializer):
    """Checks the request body: {"start": "...", "finish": "..."}."""

    start = serializers.CharField(max_length=200)
    finish = serializers.CharField(max_length=200)


def build_route_response(
    start: Location, finish: Location, route: Route, plan: FuelPlan, mpg: float, range_miles: float
) -> dict:
    """Turn the trip and its fuel plan into the JSON the API returns.

    Args:
        start: where the trip begins.
        finish: where the trip ends.
        route: the road route from OSRM.
        plan: the fuel plan for that route.
        mpg: the vehicle's miles per gallon, shown back to the caller.
        range_miles: the vehicle's range on a full tank, shown back.

    Returns:
        A dict ready for Response(). Money is rounded to cents, and
        route_cost + detour_cost always equals total_cost exactly.
        "map" is a GeoJSON FeatureCollection (the route line plus one point
        per fuel stop) that any map tool, such as geojson.io, can draw.
    """
    total = round_money(plan.total_cost)
    detour = round_money(plan.detour_cost)
    stops = [
        {
            "order": n,
            "name": s.station.name,
            "address": s.station.address,
            "city": s.station.city,
            "state": s.station.state,
            "lat": s.station.lat,
            "lng": s.station.lng,
            "mile_marker": round(s.station.mile_marker, 1),
            "miles_off_route": round(s.station.offset_miles, 1),
            "price_per_gallon": _num(round_money(s.station.price)),
            "gallons": round(s.gallons, 2),
            "cost": _num(round_money(s.cost)),
        }
        for n, s in enumerate(plan.stops, start=1)
    ]
    features = [{"type": "Feature", "geometry": route.geometry, "properties": {"kind": "route"}}]
    features += [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [stop["lng"], stop["lat"]]},
            "properties": {"kind": "fuel_stop", "order": stop["order"], "name": stop["name"],
                           "gallons": stop["gallons"], "cost": stop["cost"]},
        }
        for stop in stops
    ]
    return {
        "start": {"query": start.label, "lat": start.lat, "lng": start.lng},
        "finish": {"query": finish.label, "lat": finish.lat, "lng": finish.lng},
        "vehicle": {"mpg": mpg, "range_miles": range_miles},
        "distance_miles": round(route.distance_miles, 1),
        "total_miles_driven": round(plan.total_miles, 1),
        "detour_miles": round(plan.detour_miles, 1),
        "total_gallons": round(plan.total_gallons, 2),
        "costs": {
            "route_cost": _num(total - detour),
            "detour_cost": _num(detour),
            "total_cost": _num(total),
        },
        "fuel_stops": stops,
        "warnings": plan.warnings,
        "map": {"type": "FeatureCollection", "features": features},
    }


def _num(amount: Decimal) -> float:
    """Money as a JSON number (already rounded to cents, so no float noise)."""
    return float(amount)
