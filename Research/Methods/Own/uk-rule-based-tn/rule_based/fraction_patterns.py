"""Fraction lexical fragments; no semantic classification or NFKC of input."""
from .resources import load_fraction_morphology

FRACTIONS = load_fraction_morphology()
VULGAR = '[' + ''.join(FRACTIONS['vulgar_fractions']) + ']'
SUPERSCRIPT = '[⁰¹²³⁴⁵⁶⁷⁸⁹]'
SUBSCRIPT = '[₀₁₂₃₄₅₆₇₈₉]'
TYPOGRAPHIC = rf'{SUPERSCRIPT}+⁄{SUBSCRIPT}+'
MIXED_SEPARATOR = r'[ \u00a0\u202f\u2060]'
SLASH = r'[/⁄]'


def fraction_families(*, capture_groups=False):
    """Single definition of recognition and exact-parser fraction families."""
    def cap(name, fragment):
        return f'(?P<{name}>{fragment})' if capture_groups else f'(?:{fragment})'
    digits = '[0-9]+'
    sign = cap('sign', r'[+\-−]')+'?'
    whole = cap('whole',digits)
    mixed_sep = cap('mixed',MIXED_SEPARATOR)
    ordinary_mixed = f'(?:{whole}{mixed_sep})?'
    special_mixed = f'(?:{whole}{mixed_sep}?)?'
    ordinary = sign + ordinary_mixed + cap('num',digits)+cap('slash',SLASH)+cap('den',digits)
    vulgar = sign + special_mixed + cap('symbol',VULGAR)
    typographic = sign + special_mixed + cap('num',SUPERSCRIPT+'+')+cap('slash','⁄')+cap('den',SUBSCRIPT+'+')
    return (('ordinary',ordinary),('vulgar',vulgar),('typographic',typographic))


def simple_fraction_pattern():
    return '(?:'+'|'.join(pattern for _,pattern in fraction_families())+')'
