"""Composable Ukrainian cardinal realization, explicit features only."""
from ..resources import load_numbers, load_cardinal_morphology
from .morphology import Case, Grammar, agreement
from .decomposition import triplet_atoms

N = load_numbers()
M = load_cardinal_morphology(N)
MAX_CARDINAL = 1000 ** (len(N['scales']) + 1) - 1


def _direct(atom: int, gender: str | None) -> str:
    if atom == 1:
        if gender is None:
            raise ValueError('unresolved_gender')
        return M['one'][gender][0]
    if atom == 2:
        if gender is None:
            raise ValueError('unresolved_gender')
        return 'дві' if gender == 'f' else 'два'
    if atom < 20:
        return N['small'][atom]
    if atom < 100:
        return N['tens'][atom // 10]
    return N['hundreds'][atom // 100]


def _atom(atom: int, features: Grammar) -> str:
    case, gender, animate = features.case, features.gender, features.animate
    if atom == 1:
        if gender is None:
            # Genitive and other oblique forms also differ by gender.
            raise ValueError('unresolved_gender')
        if case == Case.ACC and gender == 'm':
            if animate is None:
                raise ValueError('unresolved_animacy')
            if animate:
                return M['one'][gender][1]
        return M['one'][gender][M['one_columns'].index(case.value)]
    if case == Case.ACC and atom in (2, 3, 4):
        if animate is None:
            raise ValueError('unresolved_animacy')
        if animate:
            return M['oblique'][str(atom)][0]
    if case in (Case.NOM, Case.ACC):
        # For 5+ use the direct-form accusative, a permitted alternative.
        return _direct(atom, gender)
    return M['oblique'][str(atom)][M['oblique_columns'].index(case.value)]


def _triplet(n: int, features: Grammar) -> list[str]:
    return [_atom(atom, features) for atom in triplet_atoms(n)]


def _scale_name(index: int, group: int, case: Case) -> str:
    _, one, few, many = N['scales'][index - 1]
    count = agreement(group)
    if case == Case.NOM or (case == Case.ACC and count != 'one'):
        return {'one': one, 'few': few, 'many': many}[count]
    number = 'singular' if count == 'one' else 'plural'
    return M['scales'][index - 1][number][M['scale_columns'].index(case.value)]


def cardinal(n: int, gender: str | None = 'm', *, case: Case | str = Case.NOM,
             animate: bool | None = None) -> str:
    """Realize nonnegative integer magnitude; defaults only for isolated use.

    A scale group uses the scale noun's gender and inanimate accusative,
    not the gender/animacy of the external counted noun.
    """
    if type(n) is not int or not 0 <= n <= MAX_CARDINAL:
        raise ValueError('integer_out_of_scope')
    features = Grammar(case, gender, animate)
    if n == 0:
        return _atom(0, features)
    parts = []
    for index in range(len(N['scales']), -1, -1):
        group = n // (1000 ** index) % 1000
        if not group:
            continue
        if index:
            g = N['scales'][index - 1][0]
            parts.extend(_triplet(group, Grammar(features.case, g, False)))
            parts.append(_scale_name(index, group, features.case))
        else:
            parts.extend(_triplet(group, features))
    return ' '.join(parts)


def sign_prefix(sign: str) -> str:
    """Retain explicit sign, even on zero; reject unrecognized signs."""
    if sign not in ('+', '-', '−', ''):
        raise ValueError('invalid_numeric_sign')
    return {'+': 'плюс ', '-': 'мінус ', '−': 'мінус ', '': ''}[sign]


def verbalize_cardinal(value, *, case: Case | str = Case.NOM,
                       gender: str | None = 'm', animate: bool | None = None) -> str:
    """Bridge from exact NumericValue; retain explicit sign including signed zero."""
    if value.fractional_digits is not None:
        raise ValueError('expected_integer_value')
    sign = sign_prefix(value.sign)
    return sign + cardinal(value.integer, gender, case=case, animate=animate)
