"""Shared magnitude decomposition for cardinal and ordinal renderers."""


def triplet_atoms(n: int) -> list[int]:
    """Return nonzero hundreds, tens and final 1..19 atoms in reading order."""
    if type(n) is not int or not 0 <= n < 1000:
        raise ValueError('expected_triplet')
    h, tail = divmod(n, 100)
    parts = [h * 100] if h else []
    if tail >= 20:
        t, tail = divmod(tail, 10)
        parts.append(t * 10)
    if tail:
        parts.append(tail)
    return parts
