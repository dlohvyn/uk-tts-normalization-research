"""Additional unambiguous STRICT currency designations.

Do not infer the currency of bare dollar/cent designations.
Legacy currencies.tsv remains unchanged.
"""
from functools import lru_cache
from .money import currency_rows
from .quantity import read_rows


@lru_cache(maxsize=1)
def _extras():
    rows = read_rows("money_unit_aliases.tsv")
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows) or set(result) != {r["id"] for r in currency_rows()}:
        raise ValueError("Invalid strict currency alias registry")
    return result


def strict_aliases(row, position):
    if position not in ("prefix", "suffix"):
        raise ValueError("Invalid currency marker position")
    raw = row[position] + "|" + _extras()[row["id"]]["extra_" + position]
    return tuple(dict.fromkeys(a for a in raw.split("|") if a and a != "$"))


def minor_aliases(row):
    return tuple(a for a in _extras()[row["id"]]["minor_suffix"].split("|") if a)
