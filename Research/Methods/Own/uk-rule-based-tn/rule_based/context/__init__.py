"""Experimental original-source context and semantic eligibility configuration."""
from .view import ContextView, ContextToken
from .guards import GuardConfig, ProtectedRegion

from .disambiguation import DisambiguationConfig, Classification, Evidence, Cue, load_cues

from .grammar import GrammarConfig, GrammarCue, GrammarResolution, load_grammar_cues
from .morphology import NounAnalysis, LexiconAnalyzer, PymorphyAnalyzer
