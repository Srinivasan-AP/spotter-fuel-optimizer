"""Tiered gazetteer name matching.

Census names carry suffixes/qualifiers that CSV cities lack ('Boise City city', 'Nashville-Davidson metropolitan
government (balance)', 'Lexington-Fayette urban county', 'Carson City'). Each Place yields three key tiers; a lookup uses the
FIRST tier that has any candidate, so a looser variant can never override an exact match:
  tier 1  normal name without suffix (+ the un-stripped name, for names that really end in 'City')
  tier 2  drop trailing 'city'; first part of a hyphenated consolidated-government name
  tier 3  the same keys with spaces removed ('Mc Calla' == 'McCalla', 'De Forest' == 'DeForest')
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Dict, Iterable, List, Tuple

from .text import city_key


def place_key_tiers(name: str) -> Tuple[set, set, set]:
    nop = re.sub(r"\(.*?\)", "", name or "")
    nop = re.sub(r"^(town|city|village|borough|township)\s+of\s+", "", nop.strip(), flags=re.I)  # 'Town of Pecos city'
    base = city_key(nop, strip_suffix=True)
    full = city_key(nop)
    t1 = {k for k in (base, full) if k}
    t2 = set()
    if base.endswith(" city"):
        t2.add(base[: -len(" city")])
    head = re.split(r"\s*[-/]\s*", nop.strip())[0]
    if head and head != nop.strip():
        t2.add(city_key(head, strip_suffix=True))
    t2 = {k for k in t2 if k} - t1
    t3 = {k.replace(" ", "") for k in (t1 | t2)}  # may repeat tier 1/2 keys: it is the only tier the space-less query hits
    return t1, t2, t3


def build_index(places: Iterable) -> List[Dict[Tuple[str, str], list]]:
    tiers: List[Dict] = [defaultdict(list), defaultdict(list), defaultdict(list)]
    for p in places:
        for tier, keys in zip(tiers, place_key_tiers(p.name)):
            for k in keys:
                tier[(p.state, k)].append(p)
    return tiers


def lookup(tiers: List[Dict], state: str, city: str) -> list:
    q = city_key(city)
    for tier, key in zip(tiers, (q, q, q.replace(" ", ""))):
        found = tier.get((state, key))
        if found:
            return found
    return []
