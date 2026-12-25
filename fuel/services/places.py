"""Matching place names, e.g. "St. Louis" in the price list to "St. Louis city" in the Census file.

Pure functions only (no database), so they are easy to test.
"""

import re

# Census names end with a legal type: "Big Cabin town", "Tomah city", "Abanda CDP".
_CENSUS_SUFFIX = re.compile(
    r"\s+(city and borough|consolidated government|unified government|"
    r"metropolitan government|urban county|city|town|village|cdp|borough|"
    r"municipality|township|plantation)$"
)
_ABBREVIATIONS = [
    (re.compile(r"\bst\.?\s"), "saint "),
    (re.compile(r"\bste\.?\s"), "sainte "),
    (re.compile(r"\bft\.?\s"), "fort "),
    (re.compile(r"\bmt\.?\s"), "mount "),
]


def lookup_key(name: str) -> str:
    """Simplify a city name, so different spellings compare as equal.

    Args:
        name: a city name, such as "St. Louis".

    Returns:
        Lower-case letters and digits only, with short forms written out.

    >>> lookup_key("St. Louis") == lookup_key("Saint Louis")
    True
    """
    s = name.lower().strip() + " "
    for pattern, replacement in _ABBREVIATIONS:
        s = pattern.sub(replacement, s)
    return re.sub(r"[^a-z0-9]", "", s)


def census_name_variants(census_name: str) -> set[str]:
    """List the names a Census place might have in the price list.

    "Indianapolis city (balance)"  -> {"indianapolis"}
    "Oklahoma City city"           -> {"oklahoma city", "oklahoma"}
    "Macon-Bibb County"            -> {"macon-bibb county", "macon"}

    Args:
        census_name: the full name from the Census file.

    Returns:
        A set of lower-case names. Pass each one through lookup_key() before
        matching.
    """
    name = re.sub(r"\(.*?\)", "", census_name).strip()
    name = _CENSUS_SUFFIX.sub("", name.lower()).strip()
    variants = {name}
    if "-" in name:
        variants.add(name.split("-")[0])
    if name.endswith(" city"):
        variants.add(name[: -len(" city")])
    return variants
