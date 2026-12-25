"""24-hour clock expressions; not elapsed durations."""
from functools import lru_cache

import pynini
from pynini.lib import pynutil

from .ordinal import ordinal_graph
from .quantity import noun_forms, read_rows
from .temporal import two_digit_number, bounded_quantity


@lru_cache(maxsize=1)
def _build():
    units = {row["id"]: noun_forms(row) for row in read_rows("duration_units.tsv")}
    hour = (pynini.cross("00", "нульова") |
            two_digit_number(1, 23, ordinal_graph("f_nom"))).optimize()
    minute = bounded_quantity(0, 59, units["minute"])
    second = bounded_quantity(0, 59, units["second"])
    return (hour + pynini.cross(":", " година ") + minute +
            pynini.closure(pynini.cross(":", " ") + second, 0, 1)).optimize()


def time_graph():
    return _build().copy()
