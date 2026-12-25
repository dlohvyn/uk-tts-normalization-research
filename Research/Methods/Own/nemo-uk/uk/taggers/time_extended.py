"""Explicit clock-time relations, separate from elapsed durations."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil, rewrite

from ..graph_utils import DIGIT, HORIZONTAL
from .ordinal import ordinal_graph
from .quantity import alias_acceptor, noun_forms, read_rows
from .temporal import two_digit_number, bounded_quantity
from .ranges import RANGE_SEPARATOR

SPACE = pynutil.insert(" ")
GAP = pynutil.delete(HORIZONTAL)


@lru_cache(maxsize=1)
def day_period_rows():
    rows = read_rows("day_periods.tsv")
    if tuple(r["id"] for r in rows) != ("AM", "PM"):
        raise ValueError("Invalid day period registry")
    return rows


@lru_cache(maxsize=1)
def clock_fields():
    units = {r["id"]: noun_forms(r) for r in read_rows("duration_units.tsv")}
    minute = bounded_quantity(0, 59, units["minute"])
    second = bounded_quantity(0, 59, units["second"])
    return minute, second


def _hour(low, high):
    return two_digit_number(low, high, ordinal_graph("f_nom"), allow_single=True)


def _tail():
    minute, second = clock_fields()
    return (pynini.cross(":", " ") + minute +
            pynini.closure(pynini.cross(":", " ") + second, 0, 1))


@lru_cache(maxsize=1)
def _h24():
    hour = _hour(1, 23) | pynini.cross("0", "нульова") | pynini.cross("00", "нульова")
    return (hour + pynutil.insert(" година") + _tail()).optimize()


def _period_marker(row):
    return GAP + pynutil.delete(alias_acceptor(row["aliases"].split("|")))


def _h12_bound(row):
    tail = pynini.closure(_tail(), 0, 1)
    ordinary = (_hour(1, 11) + pynutil.insert(" година") + tail +
                pynutil.insert(" " + row["formal"]))
    twelve = (_hour(12, 12) + pynutil.insert(" година " + row["twelve"]) + tail)
    return (ordinary | twelve).optimize()


def _word_period():
    # Word periods preserve their literal semantics, not a guessed AM/PM.
    period = alias_acceptor(("ранку", "дня", "вечора", "ночі"))
    hour_marker = alias_acceptor(("год", "година"))
    return (_hour(1, 12) + GAP + pynutil.delete(hour_marker) +
            pynutil.insert(" година ") + GAP + period).optimize()


@lru_cache(maxsize=1)
def _build():
    h24 = _h24()
    branches = [h24, h24 + RANGE_SEPARATOR + h24, _word_period()]
    marked = []
    for row in day_period_rows():
        bound = _h12_bound(row)
        marker = _period_marker(row)
        marked.append(bound + marker)
        # Shared marker is semantically repeated for both bounds.
        branches.append(bound + RANGE_SEPARATOR + bound + marker)
    h12 = pynini.union(*marked).optimize()
    branches.extend((h12, h12 + RANGE_SEPARATOR + h12))
    return pynini.union(*branches).optimize()


def time_extended_graph():
    """Nonlegacy H24/H12 and compact same-cycle ranges."""
    return _build().copy()


def read_clock(raw):
    if not isinstance(raw, str):
        raise TypeError("raw must be a string")
    return rewrite.one_top_rewrite(pynini.accep(pynini.escape(raw)), time_extended_graph())


@lru_cache(maxsize=1)
def clock_like_surface():
    """Lexical guard, not an acceptance grammar."""
    digits = pynini.closure(DIGIT, 1)
    fields = digits + pynini.closure(":" + digits, 1, 2)
    period = alias_acceptor([a for r in day_period_rows() for a in r["aliases"].split("|")])
    marker = HORIZONTAL + period
    marked = (digits | fields) + marker
    words = digits + HORIZONTAL + alias_acceptor(("год", "година")) + HORIZONTAL + alias_acceptor(
        ("ранку", "дня", "вечора", "ночі"))
    dash = pynini.closure(HORIZONTAL, 0, 1) + "–" + pynini.closure(HORIZONTAL, 0, 1)
    # A clock-shaped expression with a named zone is deferred, not split.
    zones = fields + HORIZONTAL + alias_acceptor(("UTC", "GMT"))
    return (fields | marked | words | zones | fields + dash + fields |
            (digits | fields) + dash + marked | marked + dash + marked).optimize()
