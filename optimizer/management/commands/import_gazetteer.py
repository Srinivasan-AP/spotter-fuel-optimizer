import json
import urllib.request

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from optimizer.importers import import_gazetteer, read_gazetteer_text


class Command(BaseCommand):
    help = "Load US Census Gazetteer 'places' (city centroids) from a local .txt/.zip, or --download it."

    def add_arguments(self, parser):
        parser.add_argument("--file", help="Path to Gazetteer places .txt or .zip")
        parser.add_argument("--download", action="store_true", help=f"Download from GAZETTEER_URL ({settings.GAZETTEER_URL})")
        parser.add_argument("--dest", default="data/gazetteer/places.zip", help="Where --download saves the zip")

    def handle(self, *args, **opts):
        path = opts["file"]
        if opts["download"]:
            import os

            os.makedirs(os.path.dirname(opts["dest"]), exist_ok=True)
            try:
                urllib.request.urlretrieve(settings.GAZETTEER_URL, opts["dest"])
            except Exception as exc:  # network errors are environment problems; give an actionable message
                raise CommandError(f"Download failed ({exc}). Download the file manually and pass --file.")
            path = opts["dest"]
        if not path:
            raise CommandError("Provide --file PATH or --download")
        stats = import_gazetteer(read_gazetteer_text(path))
        self.stdout.write(json.dumps(stats, indent=2))
