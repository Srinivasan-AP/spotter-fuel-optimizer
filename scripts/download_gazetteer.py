"""Fetch and unpack Census 2026 Gazetteer Places (public Census source)."""
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile
URL="https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2026_Gazetteer/2026_Gaz_place_national.zip"
out=Path("data/gazetteer_2026_places.txt"); out.parent.mkdir(parents=True,exist_ok=True)
archive=out.with_suffix(".zip")
with urlopen(URL,timeout=45) as response: archive.write_bytes(response.read())
with ZipFile(archive) as zf:
    members=[n for n in zf.namelist() if n.lower().endswith(".txt")]
    if not members: raise SystemExit("No text file found in Census Gazetteer ZIP")
    out.write_bytes(zf.read(members[0]))
archive.unlink()
print(f"Saved {out}")
