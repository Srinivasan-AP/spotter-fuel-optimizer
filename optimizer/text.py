"""City-name normalisation shared by the gazetteer and fuel-price importers."""
import re

_SUFFIXES = [
    "city and borough", "consolidated government", "metropolitan government", "unified government",
    "urban county", "municipality", "borough", "village", "town", "city", "cdp", "township", "comunidad", "zona urbana",
]
_ABBREV = [(r"\bsaint\b", "st"), (r"\bfort\b", "ft"), (r"\bmount\b", "mt"), (r"\bpoint\b", "pt"), (r"\bsainte\b", "ste")]


def squash_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def city_key(name: str, strip_suffix: bool = False) -> str:
    """Lower-case, drop punctuation, unify St/Saint, Ft/Fort, Mt/Mount. Gazetteer names carry a trailing LSAD word
    ('Tomah city') which is removed with strip_suffix=True."""
    s = squash_ws(name).lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", "", s)
    if strip_suffix:
        s = re.sub(r"[./,]", " ", s)
        s = squash_ws(s)
        for suf in sorted(_SUFFIXES, key=len, reverse=True):
            if s.endswith(" " + suf):
                s = s[: -len(suf) - 1]
                break
    s = re.sub(r"[.'`]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    for pat, rep in _ABBREV:
        s = re.sub(pat, rep, s)
    return squash_ws(s)
