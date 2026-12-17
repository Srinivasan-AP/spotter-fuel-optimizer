import tempfile
from pathlib import Path
from django.test import SimpleTestCase
from optimizer.management.commands.import_fuel_prices import Command

class GazetteerImportTests(SimpleTestCase):
    def test_census_place_type_suffix_and_internal_point_fields(self):
        text="USPS|NAME|INTPTLAT|INTPTLONG\nTX|Austin city|30.2672|-97.7431\nTX|Big Cabin city|36.537|-95.221\nON|Toronto city|43.7|-79.4\n"
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"places.txt"; p.write_text(text,encoding="utf-8")
            places=Command.read_places(p)
        self.assertEqual({x["name"] for x in places},{"Austin","Big Cabin"})
        self.assertEqual(places[0]["longitude"],-97.7431)
        self.assertEqual(places[0]["aliases"],{"Austin city"})
