"""The HTTP endpoint: POST /api/route/."""

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import RouteRequestSerializer, build_route_response
from .services.fuel_plan import NoFuelPlanError, plan_fuel_stops
from .services.geocode import LocationNotFound, resolve_location
from .services.routing import OSRMClient, RoutingError
from .services.stations import candidate_stations, stations_near_route


class RouteView(APIView):
    def post(self, request):
        """Plan a trip: the route, where to buy fuel, and what it costs.

        Request body: {"start": "Chicago, IL", "finish": "Dallas, TX"}

        Errors come back as {"error": "..."}: 400 for an unknown location,
        422 if no fuel plan is possible, 502 if the routing service fails.
        Missing or invalid fields also give a 400, in DRF's own format.
        """
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            start = resolve_location(serializer.validated_data["start"])
            finish = resolve_location(serializer.validated_data["finish"])

            osrm = OSRMClient(settings.OSRM_BASE_URL, settings.OSRM_TIMEOUT_SECONDS)
            route = osrm.get_route(start.coords, finish.coords)

            candidates = candidate_stations(route.points, settings.ROUTE_BUFFER_MILES)
            stations = stations_near_route(route.points, candidates, settings.ROUTE_BUFFER_MILES)
            fuel_plan = plan_fuel_stops(
                stations,
                route_miles=route.distance_miles,
                range_miles=settings.VEHICLE_RANGE_MILES,
                mpg=settings.VEHICLE_MPG,
            )
        except LocationNotFound as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except RoutingError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except NoFuelPlanError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        return Response(
            build_route_response(
                start,
                finish,
                route,
                fuel_plan,
                mpg=settings.VEHICLE_MPG,
                range_miles=settings.VEHICLE_RANGE_MILES,
            )
        )
