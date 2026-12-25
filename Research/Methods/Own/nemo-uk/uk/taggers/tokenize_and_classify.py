"""Sentence-level weighted classifier with multi-chunk cardinal support."""
import pynini
from pynini.lib import pynutil
from ..graph_utils import (GraphFst, cached_graph, field, LEFT, RIGHT, CHUNK, NEMO_CHAR,
                           delete_space, SENTENCE_SPACE)
from ..numeric_grammars import numeric_taggers
from ..reading_policy import ReadingProfile
from .quantity_guards import quantity_guard_for_profile
from .number_formats import ENGLISH, english_numeric_guard

class ClassifyFst(GraphFst):
    def __init__(self, input_case='cased', deterministic=True, cache_dir=None,
                 overwrite_cache=False, whitelist=None, *, wfst_extensions=False,
                 identifier_extensions=False):
        if input_case not in ('cased', 'lower_cased'):
            raise ValueError('Invalid input_case')
        if not deterministic or whitelist is not None:
            raise NotImplementedError('MVP: deterministic only; no whitelist')
        if identifier_extensions and not wfst_extensions:
            raise ValueError('identifier_extensions requires wfst_extensions')
        super().__init__(name='tokenize_and_classify', kind='classify', deterministic=deterministic)
        key = 'tagger_' + input_case + ('_expressions' if wfst_extensions else '')
        key += '_identifiers' if identifier_extensions else ''
        self.fst = cached_graph(cache_dir, key, overwrite_cache,
                               lambda: self.build(wfst_extensions=wfst_extensions,
                                                  identifier_extensions=identifier_extensions),
                               optimize=not wfst_extensions)

    @staticmethod
    def build(raw=False, profile=ReadingProfile.LEGACY, format_locale=None, *,
              wfst_extensions=False, identifier_extensions=False):
        if identifier_extensions and not wfst_extensions:
            raise ValueError('identifier_extensions requires wfst_extensions')
        number = numeric_taggers(raw=raw, profile=profile, format_locale=format_locale)
        # Optional nonempty punctuation fields; no empty values for TokenParser.
        left = pynini.closure(field('prefix', LEFT - pynini.accep('')) + pynutil.insert(' '), 0, 1)
        right = pynini.closure(pynutil.insert(' ') + field('suffix', RIGHT - pynini.accep('')), 0, 1)
        numeric = left + number + right
        passthrough = field('name', CHUNK)
        # Prefer one valid cardinal over a protected numeric run, and a
        # protected run over splitting it into multiple cardinal tokens.
        # All costs are positive; a split cannot beat the whole-run guard.
        protected = field('name', quantity_guard_for_profile(profile))
        choice = (pynutil.add_weight(numeric, 1.0) |
                  pynutil.add_weight(protected, 1.5) |
                  pynutil.add_weight(passthrough, 100.0))
        if format_locale in ENGLISH:
            # Valid explicit standalone numeric relation costs 0.9.
            # Protect unsupported compounds/invalid separator forms at
            # 0.95 instead of letting a default Ukrainian reading win.
            choice |= pynutil.add_weight(field('name', LEFT + english_numeric_guard() + RIGHT), 0.95)
        token = pynutil.insert('tokens { ') + choice + pynutil.insert(' }')
        sep = pynini.cross(pynini.closure(SENTENCE_SPACE, 1), ' ')
        # At sentence end a graphic abbreviation's final dot can also be
        # sentence punctuation. Keep the dot via the existing suffix field.
        dotted = pynini.closure(NEMO_CHAR) + "."
        final_abbr = (left + numeric_taggers(raw=raw, name="abbreviation", domain=dotted, profile=profile)
                      + pynutil.insert(' suffix: "."'))
        final_choice = choice | pynutil.add_weight(final_abbr, 0.75)
        final_token = pynutil.insert('tokens { ') + final_choice + pynutil.insert(' }')
        if wfst_extensions:
            from ..wfst_extensions import extend_classifier
            abbreviation = (pynutil.insert('tokens { ') + pynutil.add_weight(final_abbr, 0.75)
                            + pynutil.insert(' }'))
            return extend_classifier(token, abbreviation, sep, raw=raw, format_locale=format_locale,
                                     identifier_extensions=identifier_extensions)
        return delete_space + pynini.closure(token + sep) + final_token + delete_space
