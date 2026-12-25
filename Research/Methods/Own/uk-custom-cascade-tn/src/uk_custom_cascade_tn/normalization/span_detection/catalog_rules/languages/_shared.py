from ...contracts import FeatureProvider, RuleDependencies
from ...structural_forms import StructuralFormId
from ..common.quantities import language_rules
from ..features.language import _LanguageFeatures
from ..primitives import _MEASUREMENT_AMOUNT, _NUMERIC, _composition, _known
from ..resources import register_language_resources


def register_foundation(language, features, resources):
    register_language_resources(language, resources)
    features.register(
        FeatureProvider(
            f"{language}.letters",
            language,
            (f"{language}.has_vowels", f"{language}.consonant_only"),
            _LanguageFeatures(language),
            (f"{language}.alphabet", f"{language}.vowels"),
        )
    )


def register_amount_rules(language, rules):
    for name, form, amount in (
        ("units", StructuralFormId.MEASUREMENT, _MEASUREMENT_AMOUNT),
        ("currencies", StructuralFormId.MONEY, _NUMERIC),
    ):
        resource = f"{language}.{name}"
        form_name = form.value
        rules.register_composition_rule(
            _composition(
                f"{language}.{form_name}",
                form,
                (amount, _known(resource)),
                dependencies=RuleDependencies(required_resources=(resource,)),
            ),
            rule_set=language,
        )
    register_quantity_rules(language, rules)


def register_quantity_rules(language, rules):
    for rule in language_rules(language):
        rules.register_composition_rule(rule, rule_set=language)
