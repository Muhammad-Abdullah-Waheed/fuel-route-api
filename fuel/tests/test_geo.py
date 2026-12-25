import pytest

from fuel.services.geo import cumulative_miles

def test_cumulative_miles():
    points = [(30.0, -90.0), (31.0, -90.0), (31.0, -91.0)]
    mile_markers = cumulative_miles(points)
    assert mile_markers[0] == 0
    assert mile_markers[1] == pytest.approx(69.1, abs=0.1)
    assert mile_markers[2] == pytest.approx(69.1 + 59.2, abs=0.1)