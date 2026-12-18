from decimal import Decimal
from pathlib import Path

import pytest

from optimizer.importers import import_fuel_prices, import_gazetteer
from optimizer.models import ImportRun, Place, Station
from optimizer.text import city_key

GAZ = (
    "USPS\tGEOID\tANSICODE\tNAME\tLSAD\tFUNCSTAT\tALAND\tAWATER\tALAND_SQMI\tAWATER_SQMI\tINTPTLAT\tINTPTLONG\n"
    "WI\t5578250\t1\tTomah city\t25\tA\t1\t1\t10.0\t0.0\t43.9786\t-90.5040\n"
    "OK\t4005000\t1\tBig Cabin town\t43\tA\t1\t1\t1.0\t0.0\t36.5410\t-95.2210\n"
    "MO\t2965000\t1\tSt. Louis city\t25\tA\t1\t1\t60.0\t0.0\t38.6359\t-90.2451\n"
    "TX\t4800001\t1\tSpringfield town\t43\tA\t1\t1\t1.0\t0.0\t31.9000\t-96.9000\n"
    "TX\t4800002\t1\tSpringfield CDP\t57\tA\t1\t1\t2.0\t0.0\t33.9000\t-99.9000\n"
    "AZ\t0400003\t1\tNearby city\t25\tA\t1\t1\t3.0\t0.0\t33.0000\t-112.0000\n"
    "AZ\t0400004\t1\tNearby CDP\t57\tA\t1\t1\t1.0\t0.0\t33.0500\t-112.0000\n"
)
HDR = "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price\n"
CSV = HDR + (
    "1,PILOT #1,\"I-94, EXIT 143\",  Tomah  ,WI,420,3.000\n"
    "1,PILOT #1,\"I-94, EXIT 143\",Tomah,WI,420,3.000\n"            # exact duplicate after whitespace normalising
    "1,PILOT  TRAVEL #1,\"I-94, EXIT 143\",Tomah,WI,420,4.000\n"      # same ID, different name + price
    "1,PILOT #1,\"I-94, EXIT 143\",Tomah,WI,420,5.000\n"
    "2,KWIK,\"I-44, EXIT 1\",Big Cabin,OK,307,3.007\n"
    "3,CANADA STOP,\"HWY 401\",Toronto,ON,1,4.500\n"
    "4,LOST STOP,\"I-10\",Nowhereville,TX,2,3.100\n"
    "5,AMBIG,\"I-35\",Springfield,TX,2,3.300\n"
    "6,CLOSE,\"I-10\",Nearby,AZ,2,3.400\n"
    "7,STL,\"I-70\",Saint Louis,MO,2,3.500\n"
)


@pytest.mark.parametrize("raw,strip,expected", [
    ("Tomah city", True, "tomah"), ("St. Louis city", True, "st louis"), ("Saint Louis", False, "st louis"),
    ("Fort Worth city", True, "ft worth"), ("  Big   Cabin  town ", True, "big cabin"), ("Boise City city", True, "boise city"),
    ("Mount Pleasant", False, "mt pleasant"), ("Anchorage municipality", True, "anchorage"), ("O'Fallon city", True, "ofallon"),
])
def test_city_key(raw, strip, expected):
    assert city_key(raw, strip_suffix=strip) == expected


@pytest.mark.django_db
def test_gazetteer_import_loads_places_and_strips_suffixes():
    stats = import_gazetteer(GAZ)
    assert stats["places_loaded"] == 7
    assert Place.objects.get(geoid="5578250").name_key == "tomah"
    assert Place.objects.get(geoid="2965000").name_key == "st louis"


@pytest.mark.django_db
def test_gazetteer_rejects_wrong_file():
    with pytest.raises(ValueError):
        import_gazetteer("a\tb\n1\t2\n")


@pytest.mark.django_db
def test_fuel_import_with_gazetteer_stats_and_statuses():
    import_gazetteer(GAZ)
    s = import_fuel_prices(CSV)
    assert s["csv_rows_read"] == 10
    assert s["exact_duplicate_rows_removed"] == 1
    assert s["unique_stations"] == 7
    assert s["located_city_centroid"] == 4  # ids 1, 2, 6 (nearby ambiguous within 15mi), 7
    assert s["excluded_non_us"] == 1
    assert s["excluded_unmatched_city"] == 1
    assert s["excluded_ambiguous_city"] == 1
    assert s["stations_with_conflicting_prices"] == 1
    assert s["usable_for_routing"] == 4
    assert ["Nowhereville, TX", 1] in [list(x) for x in s["unmatched_city_sample"]]
    assert ImportRun.objects.filter(kind="fuel_prices").exists()


@pytest.mark.django_db
def test_median_price_policy_and_canonical_name():
    import_gazetteer(GAZ)
    import_fuel_prices(CSV)
    st = Station.objects.get(opis_id=1)
    assert st.price == Decimal("4.000000")  # median of 3, 4, 5 (duplicate 3.000 removed first)
    assert (st.price_min, st.price_max, st.price_rows) == (Decimal("3"), Decimal("5"), 3)
    assert st.city == "Tomah" and st.status == Station.Status.OK
    assert st.latitude == pytest.approx(43.9786) and st.geo_precision == "city_centroid"


@pytest.mark.django_db
def test_unmatched_and_non_us_have_no_coordinates_never_invented():
    import_gazetteer(GAZ)
    import_fuel_prices(CSV)
    for oid in (3, 4, 5):
        st = Station.objects.get(opis_id=oid)
        assert st.latitude is None and st.longitude is None and st.geo_precision == "none"
    assert Station.objects.get(opis_id=3).status == Station.Status.NON_US
    assert Station.objects.get(opis_id=4).status == Station.Status.UNMATCHED
    assert Station.objects.get(opis_id=5).status == Station.Status.AMBIGUOUS


@pytest.mark.django_db
def test_nearby_same_name_places_resolve_to_largest_land_area():
    import_gazetteer(GAZ)
    import_fuel_prices(CSV)
    st = Station.objects.get(opis_id=6)
    assert st.status == Station.Status.OK and st.latitude == pytest.approx(33.0)


@pytest.mark.django_db
def test_import_without_gazetteer_flags_instead_of_guessing_then_relocates_after_load():
    s = import_fuel_prices(CSV)
    assert s["gazetteer_loaded"] is False and s["located_city_centroid"] == 0
    assert s["excluded_no_gazetteer"] == 6 and s["excluded_non_us"] == 1
    assert Station.objects.filter(latitude__isnull=False).count() == 0
    import_gazetteer(GAZ)
    s2 = import_fuel_prices(CSV)  # pipeline can be completed later by re-running
    assert s2["located_city_centroid"] == 4


@pytest.mark.django_db
def test_import_is_idempotent():
    import_gazetteer(GAZ)
    import_fuel_prices(CSV)
    import_fuel_prices(CSV)
    assert Station.objects.count() == 7


@pytest.mark.django_db
def test_missing_csv_columns_rejected():
    with pytest.raises(ValueError):
        import_fuel_prices("a,b\n1,2\n")


REAL = Path(__file__).resolve().parent.parent / "data" / "fuel-prices-for-be-assessment.csv"


@pytest.mark.django_db
@pytest.mark.skipif(not REAL.exists(), reason="dataset not present")
def test_real_dataset_counts_match_documented_analysis():
    s = import_fuel_prices(REAL.read_text(encoding="utf-8-sig"))
    assert s["csv_rows_read"] == 8151
    assert s["exact_duplicate_rows_removed"] == 26
    assert s["unique_stations"] == 6738
    assert s["stations_with_conflicting_prices"] == 597
    assert s["located_city_centroid"] == 0 and s["excluded_no_gazetteer"] + s["excluded_non_us"] == 6738
    assert Station.objects.filter(latitude__isnull=False).count() == 0  # nothing fabricated
