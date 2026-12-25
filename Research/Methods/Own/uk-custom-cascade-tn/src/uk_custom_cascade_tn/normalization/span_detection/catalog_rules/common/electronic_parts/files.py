from ....structural_forms import StructuralFormId as F
from ...connectors import _COLON, _DOT, _all_tight
from ...primitives import _WORD, _composition, _hypothesis, _literal, _operand, _shape
from ._shared import nearby, word_char
from .tails import can_append, next_closers, projected, tail_append_guard, tail_atom

_FILE_SYMBOLS = "/\\-_~+@&=$#%"


def _root_start(ctx):
    before = nearby(ctx.static, ctx.operands[0].start, -1)
    return not (word_char(before) or (before and before in ":/\\.#@_%~-"))


def _complete_file(ctx):
    end = ctx.operands[-1].end
    closers = next_closers(ctx)
    return not closers and not can_append(ctx.static, end, closers, _FILE_SYMBOLS, escapes=False)


def rules():
    slash = _literal("/")
    backward = _literal("\\")
    separator = _literal("/", "\\")
    drive = _operand((_WORD,), _shape(r"[A-Za-z]"))
    uri_scheme = _operand((_WORD,), _shape(r"(?i:file)"))
    atom = tail_atom(_FILE_SYMBOLS + ".,;!:()[]")
    step = tail_append_guard(_FILE_SYMBOLS, escapes=False)
    return (
        *(
            _composition(
                f"file_root_{name}",
                F.FILE_PATH_ROOT,
                pattern,
                _all_tight,
                _root_start,
                candidate=False,
            )
            for name, pattern in (
                ("relative", (_DOT, separator)),
                ("parent", (_DOT, _DOT, separator)),
                ("home", (_literal("~"), slash)),
                ("drive", (drive, _COLON, separator)),
                ("unc", (backward, backward)),
                ("uri", (uri_scheme, _COLON, slash)),
            )
        ),
        *projected(
            "file_path_absolute",
            F.FILE_PATH,
            (slash, atom),
            _complete_file,
            _root_start,
            step,
            track_closers=True,
        ),
        *projected(
            "file_path_extend",
            F.FILE_PATH,
            (_hypothesis(F.FILE_PATH_ROOT, F.FILE_PATH), atom),
            _complete_file,
            step,
            track_closers=True,
        ),
    )
