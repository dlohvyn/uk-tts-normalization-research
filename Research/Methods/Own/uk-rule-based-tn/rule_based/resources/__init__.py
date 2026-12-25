"""Validated, case-sensitive lexical resources; no implicit alias folding."""
import json
from pathlib import Path
from dataclasses import dataclass
from types import MappingProxyType
from collections.abc import Mapping
from .nouns import NounLexeme, make_noun

ROOT = Path(__file__).parent


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=_unique)


def _word(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


@dataclass(frozen=True)
class UnitLexeme:
    id: str
    aliases: tuple[str, ...]
    gender: str
    forms: Mapping[str, str]
    category: str = "measurement"
    coverage: str = "core_candidate"
    noun: NounLexeme | None = None


def load_units(path=None):
    entries = read_json(path or ROOT / 'units.json')
    if not isinstance(entries, dict) or not entries:
        raise ValueError('nonempty unit registry required')
    aliases = {}
    for key, entry in entries.items():
        if not _word(key) or not isinstance(entry, dict):
            raise ValueError(f'invalid unit: {key}')
        if entry.get('gender') not in ('m', 'f', 'n'):
            raise ValueError(f'bad gender: {key}')
        if not isinstance(entry.get('aliases'), list) or not entry['aliases']:
            raise ValueError(f'bad aliases: {key}')
        noun = make_noun(key, entry)
        category = entry.get('category', 'measurement')
        coverage = entry.get('coverage', 'core_candidate')
        if category not in ('measurement', 'temporal') or coverage not in ('core_candidate', 'extension_candidate'):
            raise ValueError(f'invalid unit metadata: {key}')
        lexeme = UnitLexeme(key, tuple(entry['aliases']), entry['gender'],
                            noun.forms, category, coverage, noun)
        for alias in lexeme.aliases:
            if not _word(alias) or alias in aliases:
                raise ValueError(f'invalid or duplicate alias: {alias!r}')
            aliases[alias] = lexeme
    return MappingProxyType(aliases)


def load_numbers(path=None):
    data = read_json(path or ROOT / 'numbers.json')
    if not isinstance(data, dict):
        raise ValueError('number registry must be an object')
    for key, size, empty in [('small', 20, 0), ('tens', 10, 2), ('hundreds', 10, 1)]:
        seq = data.get(key)
        if not isinstance(seq, list) or len(seq) != size or seq[:empty] != [''] * empty or not all(_word(x) for x in seq[empty:]):
            raise ValueError(f'invalid number table: {key}')
    scales = data.get('scales')
    if not isinstance(scales, list) or not scales or not all(isinstance(s, list) and len(s) == 4 and s[0] in ('m','f','n') and all(_word(x) for x in s[1:]) for s in scales):
        raise ValueError('invalid scales')
    return data


def load_guard_aliases():
    """Recognition-only lexicon; not evidence of implemented class coverage."""
    data = read_json(ROOT / 'guard_aliases.json')
    if not isinstance(data, dict) or any(not isinstance(v, list) or not v or not all(_word(x) for x in v) for v in data.values()):
        raise ValueError('invalid guard registry')
    return data


def load_cardinal_morphology(numbers=None, path=None):
    """Validate the paradigm shape and alignment with existing magnitude lexicon."""
    numbers = load_numbers() if numbers is None else numbers
    data = read_json(path or ROOT / 'cardinal_morphology.json')
    cols = ['genitive', 'dative', 'instrumental', 'locative']
    one_cols = ['nominative', 'genitive', 'dative', 'accusative', 'instrumental', 'locative']
    scale_cols = ['genitive', 'dative', 'accusative', 'instrumental', 'locative']
    if not isinstance(data, dict) or data.get('oblique_columns') != cols or data.get('one_columns') != one_cols or data.get('scale_columns') != scale_cols:
        raise ValueError('invalid morphology columns')
    def row(value, size):
        return isinstance(value, list) and len(value) == size and all(_word(w) for w in value)
    keys = {str(i) for i in [0, *range(2,20), *range(20,100,10), *range(100,1000,100)]}
    oblique = data.get('oblique')
    if not isinstance(oblique, dict) or set(oblique) != keys or not all(row(v,4) for v in oblique.values()):
        raise ValueError('invalid oblique paradigms')
    one = data.get('one')
    if not isinstance(one,dict) or set(one) != {'m','f','n'} or not all(row(v,6) for v in one.values()) or one['m'][0] != numbers['small'][1]:
        raise ValueError('invalid one paradigms')
    scales = data.get('scales')
    ids = ['thousand','million','billion','trillion']
    if not isinstance(scales,list) or len(scales) != len(numbers['scales']) or len(scales) != len(ids):
        raise ValueError('invalid scale paradigms')
    for s, expected in zip(scales, ids):
        if not isinstance(s,dict) or s.get('id') != expected or not row(s.get('singular'),5) or not row(s.get('plural'),5):
            raise ValueError('invalid scale paradigm')
    return data


def load_ordinal_morphology(path=None):
    """Validate ordinal lexical stems and explicit compound overrides."""
    data = read_json(path or ROOT / 'ordinal_morphology.json')
    keys = {str(i) for i in [*range(20), *range(20, 100, 10), *range(100, 1000, 100)]}
    def stem(s):
        return _word(s) and s.replace('’', '').isalpha()
    if not isinstance(data, dict) or set(data) != {'atoms','scale_stems','compound_prefix_overrides','compound_atom_overrides'}:
        raise ValueError('invalid ordinal resource')
    atoms = data['atoms']
    if not isinstance(atoms, dict) or set(atoms) != keys:
        raise ValueError('invalid ordinal atoms')
    for k, v in atoms.items():
        if not isinstance(v, dict) or set(v) != {'stem','group'} or not stem(v['stem']) or v['group'] != ('soft' if k == '3' else 'hard'):
            raise ValueError(f'invalid ordinal atom: {k}')
    scales = data['scale_stems']
    if not isinstance(scales, list) or len(scales) != len(load_numbers()['scales']) or not all(stem(s) for s in scales):
        raise ValueError('invalid ordinal scales')
    for field, allowed in [('compound_prefix_overrides', {str(i) for i in range(2,1000)}), ('compound_atom_overrides', keys - {'0'})]:
        table = data[field]
        if not isinstance(table, dict) or any(k not in allowed or not stem(v) for k,v in table.items()):
            raise ValueError(f'invalid {field}')
    return data


def load_fraction_morphology(path=None):
    """Validate the approved Unicode inventory and candidate lexical paradigms."""
    import unicodedata
    data = read_json(path or ROOT / 'fraction_morphology.json')
    expected = set('¼½¾') | {chr(i) for i in range(0x2150, 0x215F)} | {'↉'}
    vulgar = data.get('vulgar_fractions')
    if not isinstance(vulgar, dict) or set(vulgar) != expected:
        raise ValueError('invalid vulgar fraction inventory')
    for char, pair in vulgar.items():
        if (not isinstance(pair, list) or len(pair) != 2
                or any(type(i) is not int for i in pair)
                or not 0 <= pair[0] < pair[1]
                or unicodedata.normalize('NFKC', char) != f'{pair[0]}⁄{pair[1]}'):
            raise ValueError(f'invalid fraction mapping: {char}')
    nouns = data.get('natural_nouns')
    if not isinstance(nouns, dict) or set(nouns) != {'2', '3', '4'}:
        raise ValueError('invalid natural fraction nouns')
    for key, entry in nouns.items():
        expected_forms = {'singular'} if key == '2' else {'singular', 'plural'}
        if not isinstance(entry, dict) or set(entry) != expected_forms:
            raise ValueError('invalid natural noun paradigms')
        if any(not isinstance(v, list) or len(v) != 6 or not all(_word(w) for w in v) for v in entry.values()):
            raise ValueError('invalid natural noun forms')
    mixed = data.get('natural_mixed')
    if not isinstance(mixed, dict) or set(mixed) != {'2','4'} or not all(_word(v) for v in mixed.values()):
        raise ValueError('invalid natural mixed templates')
    return data


def load_nouns(path=None):
    """Registry of confirmed lexical objects (not a class/alias detector)."""
    data = read_json(path or ROOT / 'quantity_nouns.json')
    if not isinstance(data, dict) or not data:
        raise ValueError('invalid noun registry')
    return MappingProxyType({key: make_noun(key, entry) for key, entry in data.items()})
