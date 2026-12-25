from ...contracts import AnchorRule, AnchorType, RuleDependencies
from ..primitives import _DIGIT, _DIGITS, _SYMBOL, _WORD, _literal, _operand
from .electronic_parts._shared import nearby, word_char
from .electronic_parts.email import _before_at
from .identifiers import identifier_label
from .initials import _initial_letter
from .math import _MATH_OPERATORS
from .quoted_literals import _literal_prefix, _quoted_payload_end


def register(rules):
    def anchor(rule_id, matcher, anchor_type, *, candidate=False, required_features=()):
        rules.register_anchor_rule(
            AnchorRule(
                f"common.{rule_id}",
                matcher,
                anchor_type,
                is_candidate=candidate,
                dependencies=RuleDependencies(required_features),
            ),
            rule_set="common",
        )

    ident_label = identifier_label()
    anchor("digit_anchor", _DIGITS, AnchorType.PRIMARY, candidate=True)
    anchor("email_anchor", _literal("@"), AnchorType.SECONDARY)
    anchor("email_local_anchor", _operand((_WORD, _DIGIT), _before_at), AnchorType.SECONDARY)
    anchor("ipv6_colon_anchor", _literal(":"), AnchorType.SECONDARY)
    anchor("file_backslash_anchor", _literal("\\"), AnchorType.SECONDARY)
    anchor("hashtag_anchor", _literal("#"), AnchorType.SECONDARY)
    anchor(
        "domain_dot_anchor",
        _operand(
            (_SYMBOL,),
            lambda ctx: (
                ctx.surface() == "."
                and word_char(nearby(ctx.static, ctx.operand.start, -1))
                and word_char(nearby(ctx.static, ctx.operand.end, 0))
            ),
        ),
        AnchorType.SECONDARY,
    )
    anchor("identifier_label_anchor", ident_label, AnchorType.SECONDARY)
    anchor("math_operator_anchor", _literal(*_MATH_OPERATORS), AnchorType.SECONDARY)
    literal_seed = _operand((_SYMBOL, _DIGIT), _literal_prefix)
    anchor("quoted_literal_seed", literal_seed, AnchorType.SECONDARY)
    anchor(
        "quoted_literal_single",
        _operand(
            (_SYMBOL,),
            lambda ctx: _quoted_payload_end(ctx.static, ctx.operand.start) == ctx.operand.end,
        ),
        AnchorType.PRIMARY,
        candidate=True,
    )
    initial_letter = _operand((_WORD,), _initial_letter)
    anchor("initials_anchor", initial_letter, AnchorType.SECONDARY)
    anchor(
        "numeric_form_anchor",
        _operand(
            (_WORD, _SYMBOL),
            lambda ctx: any(
                key in ctx.operand.attributes
                for key in ("fraction", "roman_value", "superscript", "subscript")
            ),
        ),
        AnchorType.PRIMARY,
        candidate=True,
        required_features=("roman_value", "fraction", "superscript", "subscript"),
    )
