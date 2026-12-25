"""Shared graph primitives and content-addressed FAR caching."""
import hashlib
import json
from time import perf_counter
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from importlib.metadata import version
import pynini
from pynini.lib import pynutil
from nemo_text_processing.text_normalization.en.graph_utils import (
    GraphFst, NEMO_CHAR, NEMO_NOT_SPACE, NEMO_WHITE_SPACE,
    delete_space, delete_extra_space,
)

ROOT = Path(__file__).resolve().parent
# Only explicitly audited, runtime-only modules are excluded. New files
# remain included by default. Do not add graph-building dependencies here.
RUNTIME_ONLY = frozenset({
    "contracts.py", "hypothesis_analysis.py", "reconstruction.py",
    "contextual_selection.py",
})


def fingerprint(root=None):
    root = ROOT if root is None else Path(root)
    digest = hashlib.sha256()
    for path in sorted(root.rglob('*')):
        if path.is_file() and path.suffix in {'.py', '.tsv'}:
            relative = path.relative_to(root).as_posix()
            if relative in RUNTIME_ONLY:
                continue
            digest.update(relative.encode())
            digest.update(path.read_bytes())
    for package in ('pynini', 'nemo-text-processing'):
        digest.update(version(package).encode())
    return digest.hexdigest()[:20]

def prepare_graph(graph, *, optimize=True):
    """Prepare the same relation for both memory and FAR execution.

    Pynini's optimize handles weighted transducers; do not force functional
    determinization on multi-output relations. Input-label sorting is done
    once, before inference composition, regardless of storage.
    """
    if optimize:
        graph = graph.optimize()
    return graph.arcsort(sort_type="ilabel")


def _preparation_event(key, source, started, graph):
    path = os.environ.get("UK_TN_PREPARATION_LOG")
    if path:
        event = {"key": key, "source": source, "seconds": perf_counter() - started,
                 "states": graph.num_states()}
        with Path(path).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event) + "\n")
    return graph


def cached_graph(cache_dir, key, overwrite, build, *, optimize=True):
    started = perf_counter()
    def construct():
        return prepare_graph(build(), optimize=optimize)
    if cache_dir is None or str(cache_dir) == 'None':
        return _preparation_event(key, "compile_memory", started, construct())
    directory = Path(cache_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f'uk_tn_{key}_{fingerprint()}.far'
    if path.is_file() and not overwrite:
        archive = pynini.Far(str(path), mode='r')
        try:
            graph = archive[key]
            return _preparation_event(key, "far_load", started, graph)
        finally:
            archive.close()
    graph = construct()
    with NamedTemporaryFile(dir=directory, suffix='.far', delete=False) as file:
        tmp = Path(file.name)
    try:
        # Export the already prepared graph without the upstream exporter's
        # implicit optimize() call. Both execution paths use the same graph.
        archive = pynini.Far(str(tmp), mode="w")
        try:
            archive[key] = graph
        finally:
            archive.close()
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return _preparation_event(key, "compile_far", started, graph)

def literal_union(chars):
    return pynini.union(*(pynini.escape(c) for c in chars)).optimize()

def field(name, graph):
    return pynutil.insert(f'{name}: "') + graph + pynutil.insert('"')

def read_field(name, graph):
    return pynutil.delete(name + ':') + delete_space + pynutil.delete('"') + graph + pynutil.delete('"')

# Keep punctuation attached to the numeric token. Avoid splitting unsupported
# decimal, date, range, identifier and other unimplemented expressions.
PREFIX = literal_union('«“([')
SUFFIX = literal_union('»”)]')
END_MARK = literal_union('.,!?;:')
LEFT = pynini.closure(PREFIX)
RIGHT = (pynini.closure(SUFFIX) + pynini.closure(END_MARK, 0, 1)
         | END_MARK + pynini.closure(SUFFIX, 1)).optimize()
# Grouping uses a single consistent horizontal separator.
GROUP_SEPARATORS = (" ", "\u00a0", "\u202f")
DIGIT = literal_union("0123456789")
SIGN = literal_union("+-−")
CHUNK = pynini.closure(NEMO_NOT_SPACE - pynini.union("\u00a0", "\u202f").optimize(), 1)
SENTENCE_SPACE = NEMO_WHITE_SPACE | literal_union(GROUP_SEPARATORS)

# Protect adjacent integer-like chunks when they cannot form one supported
# cardinal. This is a lexical safeguard, not a general compound-entity parser.
NUMERIC_CHUNK = pynini.closure(SIGN, 0, 1) + pynini.closure(DIGIT, 1)
NUMERIC_RUN = (LEFT + NUMERIC_CHUNK +
               pynini.closure(pynini.closure(literal_union(GROUP_SEPARATORS), 1)
                              + NUMERIC_CHUNK, 1) + RIGHT).optimize()

# Guard decimal-looking multi-chunk expressions even when grouping/precision
# is invalid. Valid grouped decimals have lower cost than this guard.
DECIMAL_LIKE = NUMERIC_CHUNK + "," + pynini.closure(DIGIT, 1)
DECIMAL_RUN = (LEFT + NUMERIC_CHUNK +
               pynini.closure(pynini.closure(literal_union(GROUP_SEPARATORS), 1)
                              + NUMERIC_CHUNK) +
               pynini.closure(literal_union(GROUP_SEPARATORS), 1)
               + DECIMAL_LIKE + RIGHT).optimize()
# Do not partially normalize unsupported mixed fractions or spaced slash forms.
HORIZONTAL = pynini.closure(literal_union(GROUP_SEPARATORS), 1)
SLASH_LIKE = literal_union("/⁄")
VULGAR_LIKE = literal_union("½⅓⅔¼¾⅕⅖⅗⅘⅙⅚⅐⅛⅜⅝⅞⅑⅒")
FRACTION_LIKE = pynini.closure(DIGIT, 1) + SLASH_LIKE + pynini.closure(DIGIT, 1)
MIXED_RUN = (LEFT + NUMERIC_CHUNK + HORIZONTAL +
             (FRACTION_LIKE | VULGAR_LIKE) + RIGHT)
SPACED_SLASH = (LEFT + NUMERIC_CHUNK +
                (HORIZONTAL + SLASH_LIKE + pynini.closure(HORIZONTAL, 0, 1) |
                 SLASH_LIKE + HORIZONTAL) +
                pynini.closure(DIGIT, 1) + RIGHT)
PROTECTED_NUMERIC_RUN = (NUMERIC_RUN | DECIMAL_RUN | MIXED_RUN | SPACED_SLASH).optimize()
