"""Reproducible profile of the fuel-price CSV. Usage: python scripts/inspect_csv.py [path]"""
import sys
import pandas as pd

CANADA = {"ON", "AB", "BC", "MB", "SK", "QC", "NS", "NB", "YT"}
path = sys.argv[1] if len(sys.argv) > 1 else "data/fuel-prices-for-be-assessment.csv"
df = pd.read_csv(path)
df.columns = ["id", "name", "addr", "city", "state", "rack", "price"]
for c in ("name", "addr", "city"):
    df[c] = df[c].str.strip()

print(f"rows={len(df)} unique_station_ids={df.id.nunique()}")
print("nulls:", df.isnull().sum().to_dict())
print("exact duplicate rows:", df.duplicated().sum())
g = df.groupby("id")
print("ids with >1 row:", (g.size() > 1).sum(),
      "| with differing price:", (g.price.nunique() > 1).sum(),
      "| with differing name:", (g.name.nunique() > 1).sum(),
      "| with differing address/city/state:",
      (g[["addr", "city", "state"]].nunique().max(axis=1) > 1).sum())
print("canadian rows:", df.state.isin(CANADA).sum(),
      "| US rows:", (~df.state.isin(CANADA)).sum())
print("price min/median/max:", df.price.min(), df.price.median(), df.price.max())
print("US (city,state) pairs to geocode:",
      df[~df.state.isin(CANADA)].drop_duplicates(["city", "state"]).shape[0])
print("columns with latitude/longitude:", [c for c in df.columns if c in ("lat", "lon", "latitude", "longitude")])
