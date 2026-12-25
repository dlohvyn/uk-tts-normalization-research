"""Ordinal realization from a known integer and explicit grammar; no detection."""
from ..resources import load_ordinal_morphology, load_numbers
from .cardinal import cardinal, MAX_CARDINAL
from .adjective import AdjectiveGrammar, AdjectiveCase, inflect_adjective
from .decomposition import triplet_atoms

O = load_ordinal_morphology()
N = load_numbers()


def _compound_prefix(group: int) -> str:
    """Genitive-derived combining stems; explicit lexical exceptions.

    The generalization to unattested complex coefficients is experimental.
    """
    if group == 1:
        return ''
    override = O['compound_prefix_overrides'].get(str(group))
    if override is not None:
        return override
    return ''.join(O['compound_atom_overrides'].get(str(a)) or cardinal(a, case='genitive')
                   for a in triplet_atoms(group))


def _cardinal_prefix(n: int) -> str:
    if n == 0:
        return ''
    words = cardinal(n).split()
    # Conventional leading bare scale name (тисяча, мільйон, ...).
    if len(words) > 1 and words[0] in ('один','одна') and words[1] in {s[1] for s in N['scales']}:
        words = words[1:]
    return ' '.join(words)


def ordinal(n: int, gender: str | None = 'm', *, case: AdjectiveCase | str = AdjectiveCase.NOM,
            number: str = 'singular', animate: bool | None = None,
            short_locative: bool = False) -> str:
    """Render 0..MAX_CARDINAL; zero and trillion forms are experimental extensions.

    Default masculine singular nominative is for isolated values only.
    For plural, gender is irrelevant. Ambiguous masculine/plural accusatives
    require explicit animacy; the short locative is opt-in.
    """
    if type(n) is not int or not 0 <= n <= MAX_CARDINAL:
        raise ValueError('ordinal_out_of_scope')
    grammar = AdjectiveGrammar(case, gender, number, animate, short_locative)
    if n == 0:
        prefix, lexeme = '', O['atoms']['0']
    elif n % 1000:
        # Only the final atom becomes ordinal; preceding cardinal atoms stay direct.
        atom = triplet_atoms(n % 1000)[-1]
        prefix, lexeme = _cardinal_prefix(n - atom), O['atoms'][str(atom)]
    else:
        # Lowest nonzero 3-digit group determines the ordinal scale word.
        index = 0
        reduced = n
        while reduced % 1000 == 0:
            reduced //= 1000
            index += 1
        group = reduced % 1000
        prefix = _cardinal_prefix(n - group * 1000 ** index)
        lexeme = {'stem': _compound_prefix(group) + O['scale_stems'][index - 1], 'group': 'hard'}
    final = inflect_adjective(lexeme['stem'], lexeme['group'], grammar)
    return f'{prefix} {final}' if prefix else final


def verbalize_ordinal(value, **features) -> str:
    """Bridge from NumericValue; reject signed/decimal input, do not drop data."""
    if value.sign or value.fractional_digits is not None:
        raise ValueError('expected_unsigned_integer_ordinal')
    return ordinal(value.integer, **features)
