from collections import Counter

from django.core.management.base import BaseCommand

from optimizer.models import Place, Station
from optimizer.text import city_key


class Command(BaseCommand):
    help = "For the most common unmatched/ambiguous CSV cities, list similar gazetteer names in the same state (to tune matching)."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=25)

    def handle(self, *args, **opts):
        bad = Station.objects.filter(status__in=[Station.Status.UNMATCHED, Station.Status.AMBIGUOUS])
        counts = Counter((s.city, s.state, s.status) for s in bad)
        for (city, state, status), n in counts.most_common(opts["limit"]):
            q = city_key(city).replace(" ", "")
            head = q[:4]
            sims = [p for p in Place.objects.filter(state=state) if head and (head in p.name_key.replace(" ", "") or p.name_key.replace(" ", "") in q)]
            names = "; ".join(f"{p.name} ({p.latitude:.2f},{p.longitude:.2f})" for p in sims[:6]) or "(no similar names in gazetteer)"
            self.stdout.write(f"{n:>3}  {city}, {state} [{status}]  ->  {names}")
