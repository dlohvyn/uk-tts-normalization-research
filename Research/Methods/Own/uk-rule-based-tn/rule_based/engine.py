"""Select an execution strategy without changing the shared rule inventory."""
from .locales import LOCALES
from .patterns import scanner
from .resources import load_units, load_guard_aliases
from .rules import DEFAULT_REGISTRY
from .registry import RuleRegistry
from .results import Result, Trace
from .execution import ExecutionStrategy
from .execution import legacy, passes, candidate_execution
from .execution.selection_strategies import SelectionConfig
from .context import GuardConfig, DisambiguationConfig, GrammarConfig


class Normalizer:
    def __init__(self, locale='uk-UA', *, units_path=None,
                 registry: RuleRegistry | None = None,
                 strategy: ExecutionStrategy | str = ExecutionStrategy.SCANNER_FIRST,
                 protect_envelopes: bool = True,
                 selection: SelectionConfig | None = None,
                 guards: GuardConfig | None = None,
                 disambiguation: DisambiguationConfig | None = None,
                 grammar: GrammarConfig | None = None,
                 punctuation_policy: str = "legacy"):
        self.locale = LOCALES[locale]
        self.units = load_units(units_path)
        self.scan = scanner(self.units, load_guard_aliases())
        self.locale_id = locale
        self.registry = DEFAULT_REGISTRY if registry is None else registry
        self.strategy = ExecutionStrategy(strategy)
        if selection is not None and not isinstance(selection, SelectionConfig):
            raise TypeError('selection requires SelectionConfig')
        if selection is not None and self.strategy is not ExecutionStrategy.CANDIDATE:
            raise ValueError('selection requires candidate execution')
        self.selection = SelectionConfig() if selection is None else selection
        if guards is not None and not isinstance(guards, GuardConfig):
            raise TypeError("guards requires GuardConfig")
        if guards is not None and self.strategy is not ExecutionStrategy.CANDIDATE:
            raise ValueError("guards requires candidate execution")
        self.guards = guards
        if disambiguation is not None and not isinstance(disambiguation,DisambiguationConfig):
            raise TypeError('disambiguation requires DisambiguationConfig')
        if disambiguation is not None and self.strategy is not ExecutionStrategy.CANDIDATE:
            raise ValueError('disambiguation requires candidate execution')
        self.disambiguation = disambiguation
        if grammar is not None and not isinstance(grammar, GrammarConfig):
            raise TypeError("grammar requires GrammarConfig")
        if grammar is not None and self.strategy is not ExecutionStrategy.CANDIDATE:
            raise ValueError("grammar requires candidate execution")
        self.grammar = grammar
        from .punctuation import POLICIES
        if punctuation_policy not in POLICIES:
            raise ValueError("unknown punctuation policy")
        if punctuation_policy != "legacy" and self.strategy is not ExecutionStrategy.CANDIDATE:
            raise ValueError("punctuation policy requires candidate execution")
        self.punctuation_policy = punctuation_policy
        if type(protect_envelopes) is not bool:
            raise TypeError('protect_envelopes must be bool')
        if self.strategy is ExecutionStrategy.SCANNER_FIRST and not protect_envelopes:
            raise ValueError('scanner_first always uses its recognition envelope')
        self.protect_envelopes = protect_envelopes
        self.rules = self.registry.compile(self.locale, self.units)
        if self.strategy is ExecutionStrategy.SEQUENTIAL:
            by_id = {rule.spec.id: rule for rule in self.rules}
            self.rules = tuple(by_id[spec.id] for spec in self.registry.rules)

    def normalize(self, text: str) -> Result:
        if self.strategy is ExecutionStrategy.SCANNER_FIRST:
            return legacy.execute(text, self.scan, self.rules, self.locale,
                                  self.units, self.locale_id)
        if self.strategy is ExecutionStrategy.CANDIDATE:
            return self.inspect_candidates(text).result
        return passes.execute(text, self.rules, self.locale, self.units,
                              self.locale_id, self.scan if self.protect_envelopes else None)

    def inspect_candidates(self, text: str) -> candidate_execution.CandidateReport:
        """Inspect all discovered matches and their selection dispositions."""
        if self.strategy is not ExecutionStrategy.CANDIDATE:
            raise ValueError('inspect_candidates requires candidate strategy')
        return candidate_execution.inspect(text, self.rules, self.locale, self.units,
                                            self.locale_id, self.scan if self.protect_envelopes else None,
                                            self.selection, self.guards, self.disambiguation, self.scan, self.grammar,
                                            self.punctuation_policy)
