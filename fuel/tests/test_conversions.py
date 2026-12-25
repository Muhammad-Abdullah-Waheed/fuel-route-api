import pytest

from fuel.services.routing import meters_to_miles


def test_one_mile():
    assert meters_to_miles(1609.344) == pytest.approx(1)
