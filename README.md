# Fuel Route API

Give it a start and a finish in the USA. It returns the driving route, where to
buy fuel along the way, and the total fuel cost.

Built with Django 6.1 and Django REST Framework. Each request makes **one**
external call, to [OSRM](https://project-osrm.org/) for the road. No API key is needed.

## Setup

Needs Python 3.12 or newer.

```bash
git clone https://github.com/Muhammad-Abdullah-Waheed/fuel-route-api.git
cd fuel-route-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

python manage.py migrate
python manage.py load_stations   # loads the towns and fuel stations
python manage.py runserver
```

Run the tests with `python -m pytest`. They never use the network.

## Using the API

`POST /api/route/`

```bash
curl -X POST http://127.0.0.1:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start": "Chicago, IL", "finish": "Dallas, TX"}'
```

`start` and `finish` can be `"City, ST"` or `"lat,lng"` (such as `"41.88,-87.63"`).

Response, shortened (this trip has 9 stops):

```json
{
  "start": {"query": "Chicago, IL", "lat": 41.837045, "lng": -87.684939},
  "finish": {"query": "Dallas, TX", "lat": 32.793333, "lng": -96.766513},
  "vehicle": {"mpg": 10, "range_miles": 500},
  "distance_miles": 961.5,
  "total_miles_driven": 997.3,
  "detour_miles": 35.8,
  "total_gallons": 99.73,
  "costs": {"route_cost": 283.99, "detour_cost": 10.58, "total_cost": 294.57},
  "fuel_stops": [
    {
      "order": 1,
      "name": "Gas N Wash",
      "address": "I-55, EXIT 285",
      "city": "Chicago",
      "state": "IL",
      "lat": 41.837045,
      "lng": -87.684939,
      "mile_marker": 0.0,
      "miles_off_route": 0.0,
      "price_per_gallon": 3.4,
      "gallons": 1.33,
      "cost": 4.52
    }
  ],
  "warnings": [],
  "map": {"type": "FeatureCollection", "features": ["..."]}
}
```

For Postman, import `docs/fuel-route-api.postman_collection.json`. It has three
ready-made requests.

**To see the map,** paste the value of `map` into [geojson.io](https://geojson.io).
It holds the route line and one point per fuel stop.

| Status | Meaning |
|---|---|
| 400 | A field is missing, or the location is not known |
| 422 | No fuel plan is possible for this route |
| 502 | The routing service failed or could not be reached |

## How it works

**Once, before any request:** `load_stations` reads the price list, drops
non-US rows, keeps the lowest price for each station, and gives each station the
coordinates of its town, from the US Census Gazetteer.

**On every request:**

1. Turn the start and finish into coordinates, using the local towns table.
2. Get the road from OSRM (the only external call).
3. Find the stations within 10 miles of the road: first a quick database query
   for a box around the route, then exact distances with NumPy.
   For Chicago to Dallas, 6,316 stations become 1,094, then 189.
4. Choose the stops. At each station:
   - if a cheaper station or the finish is in range, buy just enough to reach it;
   - otherwise, fill the tank and go to the cheapest station in range.

| File | Job |
|---|---|
| `fuel/views.py` | Runs the steps and turns errors into status codes |
| `fuel/serializers.py` | Checks the input and builds the response |
| `fuel/services/geocode.py` | Text to coordinates |
| `fuel/services/routing.py` | The OSRM client |
| `fuel/services/stations.py` | Stations near the road |
| `fuel/services/fuel_plan.py` | Where to stop, how much to buy, the cost |
| `fuel/management/commands/load_stations.py` | Loads the data |

## Assumptions

- The vehicle has a 500-mile range and drives 10 miles per gallon.
- The tank is **empty** at the start, so all the fuel for the trip is paid for.
  The first stop is the station nearest the start.
- Driving from the road to a station and back uses fuel too. It is included in
  the total, and also shown separately as `detour_cost`.

## Known limits

- The price list has no coordinates, so a station is placed at the centre of its
  town and can be a few miles off. Detours are straight-line estimates.
- 310 stations are skipped, because their town was not found in the Census file.
- With detours, the greedy plan is not always the cheapest one possible. For
  Chicago to Dallas it costs $294.57, while a separate check that tried many more
  plans found one for about $287 (about 3% less). See
  [docs/future-improvements.md](docs/future-improvements.md).
- Some stops are close together and buy very little (1.3 gallons at the first
  stop of that trip), because the rule looks only at price. It gives no cost to
  the time a stop takes.
- The free OSRM server takes most of the response time, usually several seconds.
  The rest of the work took under one second in my tests, even from New York to
  Los Angeles. `OSRM_BASE_URL` can point to a private OSRM server instead.

## Possible improvements

In the order I would do them:

1. **Cache routes.** OSRM is by far the slowest step, so a repeated trip should
   not call it again.
2. **More exact station positions.** Many addresses name a highway exit
   ("I-44, EXIT 283"). Matching them to exits in OpenStreetMap would replace the
   town centre with the real exit, and make the detours more accurate.
3. **A cheaper plan when there are detours.** Dynamic programming over
   (station, fuel left) would compare more plans than the greedy rule, and a
   small cost per stop would avoid very small purchases. See
   [docs/future-improvements.md](docs/future-improvements.md).
4. **A spatial index for the station search.** Today every station in the box is
   compared with every kept route point. A KD-tree, or PostGIS, would skip most
   of the far ones. This step already takes well under a second, so it matters
   only with many more stations or much more traffic.

## Settings

Optional environment variables: `OSRM_BASE_URL`, `OSRM_TIMEOUT_SECONDS` (10),
`ROUTE_BUFFER_MILES` (10), `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`.
