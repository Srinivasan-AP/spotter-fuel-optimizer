import pytest
from django.core.cache import cache

from optimizer.models import Place, Station
from tests.fakes import FakeProvider


@pytest.fixture(autouse=True)
def _isolation(settings):
    cache.clear()
    settings.ROUTING_PROVIDER = "tests.fakes.FakeProvider"
    FakeProvider.reset()
    yield
    cache.clear()


def make_station(opis_id, lat, lon, price, status=Station.Status.OK, name=None, city="Testville", state="TX", rows=1):
    return Station.objects.create(
        opis_id=opis_id, name=name or f"STATION {opis_id}", address="I-0, EXIT 1", city=city, state=state, rack_id=1,
        price=price, price_min=price, price_max=price, price_rows=rows, latitude=lat, longitude=lon,
        geo_precision="city_centroid" if lat is not None else "none", status=status,
    )


@pytest.fixture
def station_factory():
    return make_station


@pytest.fixture
def place_factory():
    def _mk(geoid, state, name, key, lat, lon, area=1.0):
        return Place.objects.create(geoid=geoid, state=state, name=name, name_key=key, latitude=lat, longitude=lon, land_sq_mi=area)
    return _mk
