import csv, statistics
from collections import Counter, defaultdict
import re
from django.db import transaction
from decimal import Decimal, InvalidOperation
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from optimizer.models import Place, Station
CANADA={"ON","AB","BC","MB","SK","QC","NS","NB","YT"}
US=set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split())
class Command(BaseCommand):
    help="Load Census Gazetteer Places and aggregate the supplied fuel-price CSV."
    def add_arguments(self,parser):
        parser.add_argument("csv_path"); parser.add_argument("--gazetteer",required=True)
    @transaction.atomic
    def handle(self,*args,**opts):
        try:
            places=self.read_places(Path(opts["gazetteer"]))
            rows=list(csv.DictReader(open(opts["csv_path"],newline="",encoding="utf-8-sig")))
        except (OSError,ValueError) as exc: raise CommandError(str(exc))
        groups=defaultdict(list); exact=set(); duplicate_rows=0; canada_rows=0
        required={"OPIS Truckstop ID","Truckstop Name","City","State","Retail Price"}
        if not rows or not required.issubset(rows[0]): raise CommandError(f"CSV requires columns: {sorted(required)}")
        for r in rows:
            key=tuple((k,(v or "").strip()) for k,v in r.items())
            if key in exact: duplicate_rows+=1; continue
            exact.add(key)
            state=(r["State"] or "").strip().upper()
            if state in CANADA: canada_rows+=1; continue
            if state not in US: continue
            city=(r["City"] or "").strip(); ident=int(r["OPIS Truckstop ID"])
            try: price=Decimal((r["Retail Price"] or "").strip())
            except InvalidOperation as exc: raise CommandError(f"Invalid price for station {ident}") from exc
            if price<=0: raise CommandError(f"Non-positive price for station {ident}")
            groups[ident].append({"name":(r["Truckstop Name"] or "").strip(),"city":city,"state":state,"price":price})
        Station.objects.all().delete(); Place.objects.all().delete()
        place_rows=[]
        place_index=defaultdict(set)
        for p in places:
            point=(p["latitude"],p["longitude"])
            for alias in set([p["name"],*p["aliases"]]):
                place_rows.append(Place(name=alias,state=p["state"],latitude=point[0],longitude=point[1]))
                place_index[(alias.casefold(),p["state"])].add(point)
        Place.objects.bulk_create(place_rows,batch_size=1000)
        imported=unmatched=0
        for ident,entries in groups.items():
            locs=Counter((x["city"],x["state"]) for x in entries); city,state=locs.most_common(1)[0][0]
            candidates=place_index.get((city.casefold(),state),set())
            if len(candidates)!=1: unmatched+=1; continue
            lat,lon=next(iter(candidates))
            name=Counter(x["name"] for x in entries).most_common(1)[0][0]
            price=statistics.median([x["price"] for x in entries])
            Station.objects.create(station_id=ident,name=name or f"Station {ident}",city=city,state=state,price=price,latitude=lat,longitude=lon)
            imported+=1
        self.stdout.write(self.style.SUCCESS(f"places={len(places)} stations_imported={imported} exact_duplicates_removed={duplicate_rows} canadian_rows_excluded={canada_rows} unmatched_or_ambiguous_city_state={unmatched}"))
    @staticmethod
    def read_places(path):
        with path.open(newline="",encoding="utf-8-sig") as fh:
            reader=csv.DictReader(fh,delimiter="|")
            required={"NAME","USPS","INTPTLAT","INTPTLONG"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames): raise ValueError("Gazetteer needs NAME, USPS, INTPTLAT and INTPTLONG columns")
            found=defaultdict(set); aliases=defaultdict(set)
            for r in reader:
                st=r["USPS"].strip().upper(); raw_name=r["NAME"].strip(); name=normalize_place_name(raw_name)
                if st in US and name:
                    key=(name.casefold(),st)
                    found[key].add((float(r["INTPTLAT"]),float(r["INTPTLONG"])))
                    aliases[key].add(raw_name)
        return [{"name":normalize_place_name(next(iter(aliases[(name_key,st)]))),"aliases":aliases[(name_key,st)],"state":st,"latitude":lat,"longitude":lon} for (name_key,st),points in found.items() for lat,lon in points]

PLACE_SUFFIXES=(" city and borough"," city and county"," consolidated government"," metropolitan government"," municipality"," borough"," village"," town"," city"," cdp")
def normalize_place_name(name):
    lowered=name.casefold()
    for suffix in PLACE_SUFFIXES:
        if lowered.endswith(suffix): return name[:-len(suffix)].strip()
    return name.strip()
