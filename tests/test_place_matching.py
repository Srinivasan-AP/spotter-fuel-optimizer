import pytest

from optimizer.importers import import_fuel_prices, import_gazetteer
from optimizer.models import Station
from optimizer.places import place_key_tiers
from optimizer.services.geocoding import resolve_location

H = "USPS\tGEOID\tANSICODE\tNAME\tLSAD\tFUNCSTAT\tALAND\tAWATER\tALAND_SQMI\tAWATER_SQMI\tINTPTLAT\tINTPTLONG\n"


def gaz(*rows):
    return H + "".join(f"{st}\t{i}\t1\t{name}\t25\tA\t1\t1\t{area}\t0.0\t{lat}\t{lon}\n"
                       for i, (st, name, lat, lon, area) in enumerate(rows, 1000))


ROWS = [
    ("ID", "Boise City city", 43.60, -116.23, 80), ("TX", "Pecos city", 31.40, -103.50, 10), ("NV", "Carson City", 39.15, -119.75, 140),
    ("TN", "Nashville-Davidson metropolitan government (balance)", 36.17, -86.78, 475),
    ("GA", "Augusta-Richmond County consolidated government (balance)", 33.36, -81.96, 300),
    ("GA", "Macon-Bibb County", 32.81, -83.70, 250), ("KY", "Lexington-Fayette urban county", 38.04, -84.46, 280),
    ("AL", "McCalla CDP", 33.33, -87.0, 20), ("WI", "DeForest village", 43.24, -89.34, 5),
    ("TX", "Pecos City city", 31.9, -103.9, 3),  # same-state sibling: exact 'Pecos' must beat looser tiers
]
CSV_H = "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price\n"


@pytest.mark.parametrize("name,t1,t2,t3", [
    ("Boise City city", {"boise city"}, {"boise"}, {"boisecity"}),
    ("Nashville-Davidson metropolitan government (balance)", {"nashville davidson"}, {"nashville"}, {"nashvilledavidson"}),
    ("Carson City", {"carson", "carson city"}, set(), None),
])
def test_key_tiers(name, t1, t2, t3):
    a, b, c = place_key_tiers(name)
    assert t1 <= a and t2 <= b
    assert t3 is None or t3 <= c


@pytest.mark.django_db
def test_known_gazetteer_quirks_now_match():
    import_gazetteer(gaz(*[r for r in ROWS if r[1] != "Pecos City city"]))
    rows = [("Boise", "ID"), ("Pecos", "TX"), ("Carson City", "NV"), ("Nashville", "TN"), ("Augusta", "GA"), ("Macon", "GA"),
            ("Lexington", "KY"), ("Mc Calla", "AL"), ("De Forest", "WI")]
    csv = CSV_H + "".join(f"{i},S{i},\"I-0\",{c},{s},1,3.0\n" for i, (c, s) in enumerate(rows, 1))
    stats = import_fuel_prices(csv)
    assert stats["located_city_centroid"] == len(rows), stats["unmatched_city_sample"]
    assert Station.objects.get(opis_id=3).latitude == pytest.approx(39.15)  # Carson City, NV
    assert Station.objects.get(opis_id=4).latitude == pytest.approx(36.17)  # Nashville, TN


@pytest.mark.django_db
def test_exact_tier_beats_looser_tier():
    import_gazetteer(gaz(("TX", "Pecos city", 31.40, -103.50, 10), ("TX", "Pecos City city", 31.9, -103.9, 3)))
    import_fuel_prices(CSV_H + "1,S,\"I-0\",Pecos,TX,1,3.0\n")
    st = Station.objects.get()
    assert st.status == "ok" and st.latitude == pytest.approx(31.40)  # tier-1 'Pecos', not tier-2 from 'Pecos City'


@pytest.mark.django_db
def test_loose_match_still_flags_far_apart_candidates_as_ambiguous():
    import_gazetteer(gaz(("TX", "Springfield town", 31.9, -96.9, 1), ("TX", "Springfield CDP", 33.9, -99.9, 2)))
    import_fuel_prices(CSV_H + "1,S,\"I-0\",Springfield,TX,1,3.0\n")
    assert Station.objects.get().status == "ambiguous_city"


@pytest.mark.django_db
def test_never_invents_when_nothing_similar():
    import_gazetteer(gaz(("TX", "Dallas city", 32.79, -96.77, 99)))
    import_fuel_prices(CSV_H + "1,S,\"I-0\",Nowhere,TX,1,3.0\n")
    st = Station.objects.get()
    assert st.status == "unmatched_city" and st.latitude is None


@pytest.mark.django_db
def test_geocoder_uses_tiered_fallback_for_request_locations():
    import_gazetteer(gaz(*[r for r in ROWS if r[1] != "Pecos City city"]))
    loc = resolve_location("Nashville, TN", "start")
    assert loc.source == "gazetteer" and loc.lat == pytest.approx(36.17)
    assert resolve_location("Boise, ID", "start").lat == pytest.approx(43.60)


@pytest.mark.django_db
def test_town_of_prefix_is_ignored_pecos_regression():
    """Real gazetteer row seen in live data: 'Town of Pecos city' (TX) must match CSV 'Pecos'."""
    import_gazetteer(gaz(("TX", "Town of Pecos city", 31.39, -103.53, 10), ("NM", "Pecos village", 35.58, -105.68, 2)))
    import_fuel_prices(CSV_H + "1,S,\"I-20\",Pecos,TX,1,3.0\n")
    st = Station.objects.get()
    assert st.status == "ok" and st.latitude == pytest.approx(31.39)
    assert resolve_location("Pecos, TX", "start").lat == pytest.approx(31.39)
