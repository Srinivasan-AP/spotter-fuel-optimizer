import json

from django.core.management.base import BaseCommand, CommandError

from optimizer.importers import import_fuel_prices


class Command(BaseCommand):
    help = "Import the fuel-price CSV. Run again after import_gazetteer to (re)locate stations. Idempotent."

    def add_arguments(self, parser):
        parser.add_argument("--csv", default="data/fuel-prices-for-be-assessment.csv")
        parser.add_argument("--ambiguity-miles", type=float, default=15.0,
                            help="Same-name places further apart than this are treated as ambiguous and excluded")

    def handle(self, *args, **opts):
        try:
            with open(opts["csv"], encoding="utf-8-sig") as fh:
                stats = import_fuel_prices(fh.read(), ambiguity_miles=opts["ambiguity_miles"])
        except FileNotFoundError:
            raise CommandError(f"CSV not found: {opts['csv']}")
        self.stdout.write(json.dumps(stats, indent=2))
        if not stats["gazetteer_loaded"]:
            self.stderr.write("WARNING: gazetteer not loaded - no station has coordinates yet. Run import_gazetteer, then re-run this command.")
