from ....structural_forms import StructuralFormId as F
from ....structural_forms import has_structural_form, structural_form_guard
from ...connectors import _COLON, _all_tight
from ...primitives import _SEQUENCE, _WORD, _composition, _hypothesis, _literal, _operand, _shape
from ._shared import nearby, word_char
from .ip import PORT
from .tails import can_append, next_closers, projected, tail_append_guard, tail_atom

_URL_SYMBOLS = "/-_~+@&=$*"
_URL_PHASES = (F.URL_PATH, F.URL_QUERY, F.URL_FRAGMENT)
_URL_STARTS = (F.URL_AUTHORITY, F.DOMAIN_NAME)


def _opens_tail(static, end, form):
    following = nearby(static, end, 0)
    if following == "/" and form is F.URL_AUTHORITY:
        return True
    if following == "?" and form in (F.URL_AUTHORITY, F.URL_PATH):
        return nearby(static, end, -1) == "/" or _has_tail_payload(static, end)
    if following == "#" and form is not F.URL_FRAGMENT:
        return nearby(static, end, -1) == "/" or _has_tail_payload(static, end)
    return False


def _has_tail_payload(static, end):
    char = nearby(static, end, 1)
    return word_char(char) or bool(char and char in _URL_SYMBOLS + "%(")


def _ends_authority(ctx):
    return not _opens_tail(ctx.static, ctx.operands[-1].end, F.URL_AUTHORITY)


def _complete(form):
    def ends(ctx):
        end = ctx.operands[-1].end
        closers = next_closers(ctx)
        return (
            not closers
            and not _opens_tail(ctx.static, end, form)
            and not can_append(ctx.static, end, closers, _URL_SYMBOLS, escapes=True)
        )

    return ends


def _open_query(ctx):
    return _opens_tail(ctx.static, ctx.operands[0].end, F.URL_PATH)


def _open_fragment(ctx):
    return _opens_tail(ctx.static, ctx.operands[0].end, F.URL_QUERY)


def _tail_rules():
    atom = tail_atom(_URL_SYMBOLS + ".,;!:%()[]")
    query_atom = tail_atom(_URL_SYMBOLS.replace("&", "").replace("=", "") + ".,;!:%()[]")
    starts = _hypothesis(*_URL_STARTS)
    path = _hypothesis(*_URL_STARTS, F.URL_PATH)
    query = _hypothesis(*_URL_STARTS, F.URL_PATH, F.URL_QUERY)
    step = tail_append_guard(_URL_SYMBOLS, escapes=True)
    return (
        *projected(
            "url_path_start",
            F.URL_PATH,
            (starts, _literal("/")),
            _complete(F.URL_PATH),
            track_closers=True,
        ),
        *projected(
            "url_query_start",
            F.URL_QUERY,
            (path, _literal("?")),
            _complete(F.URL_QUERY),
            _open_query,
            track_closers=True,
        ),
        *projected(
            "url_fragment_start",
            F.URL_FRAGMENT,
            (query, _literal("#")),
            _complete(F.URL_FRAGMENT),
            _open_fragment,
            track_closers=True,
        ),
        *(
            rule
            for form in _URL_PHASES
            for rule in projected(
                f"{form.value}_extend",
                form,
                (_hypothesis(form), query_atom if form is F.URL_QUERY else atom),
                _complete(form),
                step,
                track_closers=True,
            )
        ),
        *(
            rule
            for name, marker in (("parameter_separator", "&"), ("value_separator", "="))
            for rule in projected(
                f"url_query_{name}",
                F.URL_QUERY,
                (_hypothesis(F.URL_QUERY), _literal(marker)),
                _complete(F.URL_QUERY),
                step,
                track_closers=True,
            )
        ),
    )


_SCHEME_WORD = _operand((_WORD,), _shape(r"(?i:https?|ftps?)"))
_HOST = _operand(
    (_SEQUENCE, _WORD),
    structural_form_guard(
        lambda ctx: (
            has_structural_form(ctx, F.DOMAIN_HOST, F.IPV4, F.IP_BRACKETED)
            if ctx.operand.hypothesis
            else ctx.surface().casefold() == "localhost"
        ),
        F.DOMAIN_HOST,
        F.IPV4,
        F.IP_BRACKETED,
    ),
)


def _no_attached_port(ctx):
    end = ctx.operands[-1].end
    return not (nearby(ctx.static, end, 0) == ":" and nearby(ctx.static, end, 1).isdecimal())


def rules():
    slash = _literal("/")
    scheme = _hypothesis(F.URL_SCHEME)
    return (
        _composition(
            "url_scheme",
            F.URL_SCHEME,
            (_SCHEME_WORD, _COLON, slash, slash),
            _all_tight,
            candidate=False,
        ),
        *projected(
            "url_authority", F.URL_AUTHORITY, (scheme, _HOST), _ends_authority, _no_attached_port
        ),
        *projected(
            "url_authority_port", F.URL_AUTHORITY, (scheme, _HOST, _COLON, PORT), _ends_authority
        ),
        *_tail_rules(),
    )
