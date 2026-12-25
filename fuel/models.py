from django.db import models


class Place(models.Model):
    """A US city/town with coordinates, loaded once from the Census Gazetteer.

    Used for two things:
      1. giving each fuel station a location (its town's centre), and
      2. turning user input like "Chicago, IL" into coordinates,
    so a request never needs an external geocoding call.
    """

    name = models.CharField(max_length=120)  # "Big Cabin"
    state = models.CharField(max_length=2)  # "OK"
    # Lower-case, punctuation-free key used for matching ("bigcabin").
    lookup_key = models.CharField(max_length=120)
    lat = models.FloatField()
    lng = models.FloatField()

    class Meta:
        indexes = [models.Index(fields=["state", "lookup_key"])]

    def __str__(self):
        return f"{self.name}, {self.state}"


class FuelStation(models.Model):
    """One truck stop from the Spotter price list, with a location."""

    opis_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=2)
    # Money: Decimal, never float, so 3.007 stays exactly 3.007.
    price = models.DecimalField(max_digits=12, decimal_places=8)
    lat = models.FloatField()
    lng = models.FloatField()

    class Meta:
        # Lets the database quickly answer "stations inside this box".
        indexes = [models.Index(fields=["lat", "lng"])]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state}) ${self.price}"
