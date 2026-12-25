"""Choosing where to buy fuel, and how much: the greedy plan.

The picture: the truck drives along the route. Each station sits at a
mile marker (how far along the road) and an offset (how far off the road).

Rules (decided with Abdullah, see README):
  * Driving from one place to another costs
        offset(from) + |mile_marker(to) - mile_marker(from)| + offset(to)
    miles. The same number is used for the 500-mile range check and for gallons.
  * The truck starts EMPTY. Its first stop is the station nearest to the start
    (ties: cheapest). The drive to it is paid at that station's price.
  * At every stop, the same greedy rule:
      - If a CHEAPER place is in range, buy just enough to reach it.
        (The finish counts as the cheapest place of all.)
      - Otherwise, fill the tank and go to the cheapest station in range.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from .stations import StationOnRoute


class NoFuelPlanError(Exception):
    """The trip can't be done: some gap between stations is longer than the range."""


@dataclass(frozen=True)
class Node:
    """A place on the trip: the start, a station, or the finish."""

    mile_marker: float
    offset_miles: float = 0.0
    price: Decimal | None = None  # None for the start and the finish
    station: StationOnRoute | None = None
    is_finish: bool = False


@dataclass(frozen=True)
class FuelStop:
    station: StationOnRoute
    gallons: float
    cost: Decimal  # gallons x price, not rounded yet


@dataclass
class FuelPlan:
    stops: list[FuelStop]
    total_miles: float  # everything driven, detours included
    detour_miles: float  # the part of total_miles spent off the road
    total_gallons: float
    total_cost: Decimal
    detour_cost: Decimal  # the share of total_cost spent on detours
    route_cost: Decimal  # total_cost - detour_cost
    warnings: list[str] = field(default_factory=list)


def drive_miles(a: Node, b: Node) -> float:
    """Count the miles the truck drives to get from one place to another.

    Includes the miles off the road: leaving `a`, driving along the route,
    then reaching `b`.

    Args:
        a: the place the truck leaves.
        b: the place the truck goes to.

    Returns:
        Total miles. Example: offsets 8 and 6 with 490 road miles -> 504.
    """
    return a.offset_miles + abs(b.mile_marker - a.mile_marker) + b.offset_miles


def choose_next_stop(nodes: list[Node], current: int, range_miles: float) -> tuple[int, bool]:
    """Choose where the truck goes next: the greedy rule.

    Args:
        nodes: all places on the trip, sorted by mile_marker. The LAST one
            is the finish.
        current: index in `nodes` of the station where the truck is now.
        range_miles: how far a full tank can go (500).

    Returns:
        A pair (index_of_next_node, fill_up):
          * fill_up=False: buy just enough to reach it.
          * fill_up=True: fill the tank, then go there.

    Raises:
        NoFuelPlanError: if no place ahead is within range_miles.

    TODO (Abdullah): write this. Steps:
      1. Look at the nodes AFTER `current`, keeping only those you can
         reach: drive_miles(nodes[current], nodes[k]) <= range_miles.
      2. If none can be reached, raise NoFuelPlanError.
      3. Walk through the reachable ones in order (nearest first). The first
         one that is the finish, or cheaper than the current station,
         wins: return (its index, False).
      4. No cheaper one? Pick the reachable STATION with the lowest price
         and return (its index, True).
    """

    for k in range(current + 1, len(nodes)):
        if drive_miles(nodes[current], nodes[k]) <= range_miles:
            if nodes[k].is_finish or (nodes[k].price is not None and nodes[k].price < nodes[current].price):
                return k, False
        else:
            break

    # No cheaper station found, pick the cheapest reachable station
    reachable_stations = [
        (k, nodes[k].price) for k in range(current + 1, len(nodes))
        if drive_miles(nodes[current], nodes[k]) <= range_miles and nodes[k].price is not None
    ]

    if reachable_stations:
        cheapest_station_index = min(reachable_stations, key=lambda x: x[1])[0]
        return cheapest_station_index, True

    raise NoFuelPlanError("No reachable station within range.")

def gallons_to_buy(
    fuel_in_tank: float, leg_miles: float, fill_up: bool, range_miles: float, mpg: float
) -> float:
    """Work out how many gallons to buy at the current station.

    Args:
        fuel_in_tank: gallons in the tank now, before buying.
        leg_miles: miles to the next stop.
        fill_up: True to fill the tank, False to buy just enough for the leg.
        range_miles: how far a full tank can go (500).
        mpg: miles the truck drives on one gallon (10).

    Returns:
        Gallons to buy. It is 0 if the tank already has enough.
        Example: 5 gallons in the tank, 150 miles to go -> 10.
    """
    
    if fill_up:
        return range_miles / mpg - fuel_in_tank
    else:
        return max(0.0, leg_miles / mpg - fuel_in_tank)
    

def pick_first_station(stations: list[StationOnRoute]) -> int:
    """Choose the first fuel stop: the station nearest to the start.

    Many stations share one town centre, so they can be equally near. Then
    the cheapest one wins.

    Args:
        stations: stations near the route. Must not be empty.

    Returns:
        The index of the chosen station in `stations`.
    """
    start = Node(mile_marker=0.0)
    return min(
        range(len(stations)),
        key=lambda i: (drive_miles(start, _node(stations[i])), stations[i].price),
    )


def plan_fuel_stops(
    stations: list[StationOnRoute],
    route_miles: float,
    range_miles: float = 500,
    mpg: float = 10,
    buffer_miles: float = 10,
) -> FuelPlan:
    """Plan the whole trip: where to stop, how much to buy, and the cost.

    Args:
        stations: stations near the route, sorted by mile_marker
            (stations_near_route() already does this).
        route_miles: length of the route, from start to finish.
        range_miles: how far a full tank can go.
        mpg: miles the truck drives on one gallon.
        buffer_miles: if the first station is farther than this from the
            start, the plan includes a warning.

    Returns:
        A FuelPlan with the stops, miles, gallons and costs. Costs are not
        rounded yet.

    Raises:
        NoFuelPlanError: if there are no stations, or the truck cannot reach
            the next one on a full tank.
    """
    if not stations:
        raise NoFuelPlanError("No fuel stations were found near this route.")

    warnings = []
    first = pick_first_station(stations)
    nodes = [_node(s) for s in stations[first:]]
    nodes.append(Node(mile_marker=route_miles, is_finish=True))

    # Getting to the first station: paid at that station's price.
    approach = drive_miles(Node(mile_marker=0.0), nodes[0])
    if approach > range_miles:
        raise NoFuelPlanError("The nearest fuel station is out of range of the start.")
    if approach > buffer_miles:
        warnings.append(
            f"No station within {buffer_miles:g} miles of the start; the first "
            f"stop is {approach:.1f} miles away (that drive is charged at its price)."
        )

    total_miles = approach
    detour_miles = nodes[0].offset_miles  # the start itself is on the road
    bought: dict[int, float] = {0: approach / mpg}  # node index -> gallons
    fuel = 0.0  # gallons in the tank on arrival at the first station
    current = 0

    while not nodes[current].is_finish:
        nxt, fill_up = choose_next_stop(nodes, current, range_miles)
        leg = drive_miles(nodes[current], nodes[nxt])
        buy = gallons_to_buy(fuel, leg, fill_up, range_miles, mpg)
        bought[current] = bought.get(current, 0.0) + buy
        fuel = fuel + buy - leg / mpg
        total_miles += leg
        detour_miles += nodes[current].offset_miles + nodes[nxt].offset_miles
        current = nxt

    stops = []
    for index, gallons in bought.items():
        if gallons <= 0:
            continue
        node = nodes[index]
        stops.append(FuelStop(node.station, gallons, _money(gallons) * node.price))

    total_gallons = sum(s.gallons for s in stops)
    total_cost = sum((s.cost for s in stops), Decimal(0))
    # Detour share of the bill = detour gallons x the average price paid.
    average_price = total_cost / _money(total_gallons)
    detour_cost = _money(detour_miles / mpg) * average_price
    return FuelPlan(
        stops=stops,
        total_miles=total_miles,
        detour_miles=detour_miles,
        total_gallons=total_gallons,
        total_cost=total_cost,
        detour_cost=detour_cost,
        route_cost=total_cost - detour_cost,
        warnings=warnings,
    )


def round_money(amount: Decimal) -> Decimal:
    """Round money to cents.

    Args:
        amount: an exact amount in dollars.

    Returns:
        The amount with 2 decimal places. Half a cent goes up: 2.345 -> 2.35.
    """
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _node(station: StationOnRoute) -> Node:
    """Turn a station into a Node, so the plan can treat every place the same.

    Args:
        station: a station found near the route.

    Returns:
        A Node with the station's mile marker, offset and price.
    """
    return Node(
        mile_marker=station.mile_marker,
        offset_miles=station.offset_miles,
        price=station.price,
        station=station,
    )


def _money(x: float) -> Decimal:
    """Turn a float into a Decimal, so money maths is exact.

    Args:
        x: any number, such as gallons (20.700000000000003).

    Returns:
        The number as a Decimal, rounded to 6 places (20.7).
    """
    return Decimal(str(round(x, 6)))
