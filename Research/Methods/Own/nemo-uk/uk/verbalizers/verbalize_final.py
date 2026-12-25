"""Compose token verbalizers into a sentence-level graph."""
import pynini
from pynini.lib import pynutil
from ..graph_utils import (GraphFst, cached_graph, read_field, LEFT, RIGHT,
                           CHUNK, delete_space, delete_extra_space)
from ..numeric_grammars import numeric_verbalizers
from ..reading_policy import ReadingProfile
from ..taggers.quantity_guards import quantity_guard_for_profile
from ..taggers.number_formats import english_numeric_guard

class VerbalizeFinalFst(GraphFst):
    def __init__(self, deterministic=True, cache_dir=None, overwrite_cache=False, *,
                 wfst_extensions=False, identifier_extensions=False):
        if not deterministic:
            raise NotImplementedError('Ukrainian MVP is deterministic only')
        if identifier_extensions and not wfst_extensions:
            raise ValueError('identifier_extensions requires wfst_extensions')
        super().__init__(name='verbalize_final', kind='verbalize', deterministic=deterministic)
        key = 'verbalizer' + ('_expressions' if wfst_extensions else '')
        key += '_identifiers' if identifier_extensions else ''
        self.fst = cached_graph(cache_dir, key, overwrite_cache,
                               lambda: self.build(wfst_extensions=wfst_extensions,
                                                  identifier_extensions=identifier_extensions),
                               optimize=not wfst_extensions)

    @staticmethod
    def build(candidates=False, profile=ReadingProfile.LEGACY, *, wfst_extensions=False,
              identifier_extensions=False, base=None):
        if identifier_extensions and not wfst_extensions:
            raise ValueError('identifier_extensions requires wfst_extensions')
        if wfst_extensions:
            from ..wfst_extensions import extend_verbalizer
            if base is None:
                base = VerbalizeFinalFst.build(candidates=candidates, profile=profile)
            return extend_verbalizer(base, candidates=candidates,
                                     identifier_extensions=identifier_extensions)
        numeric = numeric_verbalizers(candidates=candidates, profile=profile)
        prefix = pynini.closure(read_field('prefix', LEFT - pynini.accep('')) + delete_space, 0, 1)
        suffix = pynini.closure(delete_space + read_field('suffix', RIGHT - pynini.accep('')), 0, 1)
        number = prefix + numeric + suffix
        plain_domain = CHUNK | quantity_guard_for_profile(profile)
        if profile is not ReadingProfile.LEGACY:
            plain_domain |= LEFT + english_numeric_guard() + RIGHT
        plain = read_field('name', plain_domain)
        token = (pynutil.delete('tokens') + delete_space + pynutil.delete('{') + delete_space
                 + (number | plain) + delete_space + pynutil.delete('}'))
        return delete_space + token + pynini.closure(delete_extra_space + token) + delete_space
