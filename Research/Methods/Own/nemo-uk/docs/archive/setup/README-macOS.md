> Historical snapshot at `9c67635`. Use the [current installation guide](../../setup.md) for active development.

# Ukrainian NeMo Text Processing — MVP 0.6

Native language extension for NVIDIA NeMo Text Processing, not a new TN runtime.
Target: Ukrainian (`uk`, external locale `uk-UA`) written-to-spoken normalization for TTS.

## Setup — macOS + existing uv and Python

Run from the extracted `nemo-uk-mvp` directory. Git, uv and a compatible CPython installation are assumed. Python 3.11 is the recommended reference version. No Conda, GPU or full NeMo toolkit is needed.

### 1. Create the project environment

```sh
python3 --version
uv venv --python 3.11 --no-python-downloads .venv
source .venv/bin/activate
```

This reuses an installed Python 3.11. If you already have a suitable `.venv`, activate it instead. If 3.11 is unavailable, use an existing compatible Python interpreter (e.g. 3.12, subject to dependency resolution), or install 3.11 only if necessary.

### 2. Install and verify Pynini

```sh
uv pip install 'pynini==2.1.7'
python -c 'import pynini; from pynini.lib import rewrite; assert rewrite.one_top_rewrite("5", pynini.cross("5", "п’ять")) == "п’ять"; print("Pynini OK")'
```

If this succeeds, skip the native build instructions below and proceed to step 3. If it fails, see **Native dependency troubleshooting**. The pinned Pynini release does not ship macOS wheels on PyPI, so a source build normally requires OpenFst 1.8.3 with GRM extensions and a C++ compiler. NeMo does not officially support pip installation on macOS.

### 3. Install the Ukrainian extension

```sh
git clone https://github.com/NVIDIA/NeMo-text-processing.git NeMo-text-processing
git -C NeMo-text-processing switch -c uk-tn-mvp
python install_extension.py NeMo-text-processing
uv pip install -e NeMo-text-processing pytest
uv pip check
```

If the sibling checkout already exists, inspect its state instead of cloning again. Verify the upstream Pynini requirement before installation; do not silently change dependency pins. The installer copies `uk/` and patches API/CLI registration. Apply once to a clean checkout. Editable installation points to the patched checkout, not the overlay.

### 4. Run tests

```sh
python -m pytest -q tests
```

Proceed to the smoke test below. For research reproducibility, record the environment after tests pass:

```sh
mkdir -p .research-env
git -C NeMo-text-processing rev-parse HEAD > .research-env/upstream-sha.txt
uv pip freeze --exclude-editable > .research-env/requirements-resolved.txt
python --version > .research-env/python-version.txt
uv --version > .research-env/uv-version.txt
python -c 'import platform; print(platform.platform()); print(platform.machine())' > .research-env/platform.txt
```

Also record the extension revision. Reproduce using the same upstream commit, extension revision, platform and dependency versions. A dependency snapshot is not a cross-platform lockfile. No `pyproject.toml` or `uv.lock` is required for this overlay workflow.

## Native dependency troubleshooting (only if step 2 fails)

Check whether the compiler tools are present:

```sh
xcode-select -p
```

If missing, run `xcode-select --install` and complete the macOS installation dialog. Obtain OpenFst 1.8.3 from the [OpenFst project](https://www.openfst.org/), extract its source archive, and run these commands inside the extracted OpenFst source directory:

```sh
./configure --enable-grm --prefix="$HOME/.local/openfst-1.8.5"
make -j2
make install
```

Return to the extension directory and activate `.venv` if needed:

```sh
export OPENFST_PREFIX="$HOME/.local/openfst-1.8.5"
export CPPFLAGS="-I$OPENFST_PREFIX/include ${CPPFLAGS:-}"
export CXXFLAGS="-I$OPENFST_PREFIX/include ${CXXFLAGS:-}"
export LDFLAGS="-L$OPENFST_PREFIX/lib -Wl,-rpath,$OPENFST_PREFIX/lib ${LDFLAGS:-}"
uv pip install 'pynini==2.1.6.post1'
```

Repeat the Pynini smoke test from step 2. Native compilation is experimental and has not been verified on your Mac. Avoid substituting the latest Homebrew OpenFst without checking compatibility.

### Fallback: Docker (only if native setup fails)

If Docker is already available, run from the extension directory:

```sh
docker run --rm -it --platform linux/amd64 \
  --mount "type=bind,source=$(dirname "$PWD"),target=/work" \
  -w "/work/$(basename "$PWD")" \
  ghcr.io/astral-sh/uv:python3.11-bookworm-slim bash
```

Inside the container:

```sh
apt-get update && apt-get install -y git build-essential
uv venv --python 3.11 --no-python-downloads .venv-linux-amd64
source .venv-linux-amd64/bin/activate
uv pip install --only-binary pynini 'pynini==2.1.6.post1'
```

Run the step 2 smoke test, then steps 3–4 (reuse an already patched checkout without rerunning the installer). Do not share virtual environments or compiled grammar caches between macOS and Linux. Do not use emulated x86_64 measurements as native macOS performance results.

References: [NeMo installation](https://github.com/NVIDIA/NeMo-text-processing), [Pynini 2.1.6.post1](https://pypi.org/project/pynini/2.1.6.post1/), [OpenFst compatibility](https://github.com/kylebgorman/pynini/blob/v2.1.6.post1/NEWS), [uv environments](https://docs.astral.sh/uv/pip/environments/).

## Updating an existing editable checkout

The installer is for first-time registration only. From this repository root,
set `NEMO_DIR` to your actual existing checkout path. Verify the target and review
any local changes before copying the updated Ukrainian overlay.

```sh
NEMO_DIR=./NeMo-text-processing
git -C "$NEMO_DIR" status --short
rsync -av uk/ "$NEMO_DIR/nemo_text_processing/text_normalization/uk/"
source .venv/bin/activate
python -m pytest -q tests
```

Skip environment reinstallation if it already works. The cache fingerprint changes
automatically with grammar/resource updates.

## Test reports

With the existing uv-managed virtual environment activated, run:

```sh
python scripts/run_tests.py
```

The command runs the full regression suite and writes:

- `outputs/test-report.md` — summary, environment, duration and non-passing cases.
- `outputs/test-report.xml` — machine-readable JUnit results.
- `outputs/normalization-results.csv` — actual input, expected output, actual output,
  PASS/FAIL/ERROR, test ID and test kind for each explicit normalization regression case.
  Open in a spreadsheet or text editor. UTF-8 preserves Ukrainian text.

- `outputs/candidate-results.jsonl` — actual candidate strings, path costs and expected coverage.

A plain `python -m pytest -q tests` also writes the XML, CSV and JSONL reports.
The CSV records explicit sentence, isolated cardinal and feature-conditioned comparisons, not cache checks,
exhaustive domain checks, or tests that never reach the comparison (e.g. setup failures).
Use serial pytest runs; parallel workers are not supported by the CSV writer.
Reports overwrite previous runs and are Git-ignored; archive them separately
if needed. The wrapper preserves pytest's exit code. No additional package
is required. Counts refer to regression tests, not dataset accuracy.

## Smoke test

```sh
python -m nemo_text_processing.text_normalization.normalize --language uk --text 'Я прочитав 25 книжок.' --cache_dir .cache/uk
```

Expected: `Я прочитав двадцять п’ять книжок.`

```python
from nemo_text_processing.text_normalization.normalize import Normalizer
tn = Normalizer(input_case='cased', lang='uk', deterministic=True,
                cache_dir='.cache/uk', post_process=False)
print(tn.normalize('Я прочитав 25 книжок.', punct_post_process=False))
```

## Scope / behavior

- ABBREVIATION, LETTERS and SYMBOL: curated lexical registries; explicit alphabet spelling; contextual selection deferred. See [NEMO-05G](../../../docs/archive/grammars/NEMO-05G.md).
- CARDINAL: canonical ASCII integers 0–999,999,999,999; optional attached +, - or −; consistently grouped triads using space, NBSP or narrow NBSP. Default nominative forms.
- DATE: Gregorian numeric dates, TIME: 24-hour clock, DURATION: ordered integer hour/minute/second expressions. See [NEMO-05F](../../../docs/archive/grammars/NEMO-05F.md).
- MEASURE: 14 unit types with integer/decimal/fraction agreement. MONEY: UAH/USD/EUR/PLN with major and minor currency units. See [NEMO-05E](../../../docs/archive/grammars/NEMO-05E.md).
- ORDINAL: 1–9999 with valid Ukrainian letter suffixes; FRACTION: simple slash and vulgar fractions, denominator 2–9999. See [NEMO-05C/D](../../../docs/archive/grammars/NEMO-05CD.md).
- Lexical atoms in TSV; compose triads and magnitudes with Pynini. Thousands use feminine units and magnitude nouns agree with the triad (11–14 exception); exact one thousand reads as «тисяча». Millions and billions retain «один» for exact one.
- Sentence classifier: weighted complete chunks or grouped integers, not regex replacements. Whole malformed adjacent integer chunks are guarded by a passthrough path (cost 1.5, valid cardinal cost 1, generic chunk cost 100).
- PLAIN and PUNCT: passthrough chunks; limited attached punctuation around cardinals is preserved.
- DIGIT: standalone 1–32 ASCII digits; automatic sentence policy for multi-digit strings starting with zero. DECIMAL: comma separator, 1–6 fractional digits, formal and comma-reading candidates. Unsupported single-token dates, period decimals, alphanumeric identifiers and out-of-range canonical integers remain unchanged. Malformed adjacent integer runs such as `1 00` and `1 234 56` remain unnormalized (whitespace may be normalized upstream). Valid grouping is preferred over separate numbers. Other compound entities, e.g. measures, spaced dates and digit-only telephone numbers, are not distinguished yet and may be partially or incorrectly normalized: do not use this MVP on unrestricted production text.
- Whitespace is collapsed by NeMo. Default cardinal forms do not resolve gender, grammatical case, or context. ASCII double quotes around numerals are not normalized in MVP. Protected markup is not supported.
- Weighted CARDINAL and DECIMAL and fixed-classification sentence candidates are available through separate APIs; no whitelist, neural ranking or private-project integration yet.
- FAR caching includes local code/resource content and dependency versions; separate cache directory per pinned upstream revision is still recommended.

## Architecture / agent contract

`uk/taggers/cardinal.py` builds the reusable number transducer and emits `cardinal { integer: "..." }`.
`uk/taggers/tokenize_and_classify.py` composes weighted sentence tags; punctuation is retained as optional `prefix` / `suffix` fields alongside the cardinal token.
`uk/verbalizers/cardinal.py` and `verbalize_final.py` consume tags using upstream token parsing and orchestration.
`uk/data/numbers/` contains language-specific lexical atoms. Do not enumerate every integer or add regex fallbacks. Keep linguistic data separate from graph operations. Add positive, negative and sentence tests before extending a grammar. Preserve the external TN Engine contract in a later adapter.

## Explicit cardinal morphology

`cardinal_graph(case="nom", gender="m", animacy="inanimate")` supports explicit nom/gen/dat/acc/ins/loc, m/f/n and explicit accusative animacy. Sentence normalization retains its nominative default. See [NEMO-03](../../../docs/archive/grammars/NEMO-03.md).

## Candidate generation

```sh
python scripts/cardinal_candidates.py '2'
python scripts/sentence_candidates.py 'Я маю 2 книжки.' --show-tags
```

See [NEMO-04](../../../docs/archive/grammars/NEMO-04.md). Candidate weights are heuristic, not contextual.

## Methodology and next task

Target: the approved TN Methodological Baseline v1.0 (2026-12-12), 13 Standard Core classes. Ten have initial regression-validated implementations; ABBREVIATION, LETTERS and SYMBOL now have initial implementations pending runtime validation. Class count is not scenario coverage. See [methodology alignment and roadmap](../../../docs/archive/grammars/METHODOLOGY-ALIGNMENT.md) for gaps, reading policies and extension boundaries. Next: validate NEMO-05G, then NEMO-05H scenario coverage audit. Preserve previous commits and the independent TEST set.

## Verification status and attribution

Native execution of revision a4cdbe7 was confirmed by the user's local regression reports (547/547 tests; Darwin arm64, Python 3.11.14, Pynini 2.1.7, NeMo 1.1.0). These reports establish regression success, not independent corpus accuracy or complete Core coverage. Subsequent grammar changes require local runtime verification.
Upstream: https://github.com/NVIDIA/NeMo-text-processing (Apache-2.0). Uses NeMo GraphFst, Normalizer, TokenParser, FAR exporter and Pynini. This extension is independently authored and is not an official NVIDIA release. Retain upstream licenses and notices in the checkout.

## Reading profiles (NEMO-05I-01)

See [policy infrastructure](../../../docs/archive/grammars/NEMO-05I-01.md). The CLI defaults to strict;
use `--profile legacy` to reproduce earlier candidates. Existing Python APIs
and native Normalizer retain legacy defaults; new `normalize_sentence` API
uses strict by default. Strict covers a subset of MONEY/MEASURE policies only.

```sh
python scripts/sentence_candidates.py '1,500 грн' --profile strict --show-tags
python scripts/sentence_candidates.py '1,500 грн' --profile simplify
python scripts/run_tests.py
```

## Shared fraction and digit primitives (NEMO-05I-02)

See [NEMO-05I-02](../../../docs/archive/grammars/NEMO-05I-02.md). Strict/simplify extend formal FRACTION and MEASURE; legacy retains prior behavior. Explicit DIGIT grouping is available via scripts/digit_sequence.py, without changing automatic classification. Run the full regression suite after overlay synchronization.

## Shared scale and range primitives (NEMO-05I-03A)

See [NEMO-05I-03A](../../../docs/archive/grammars/NEMO-05I-03A.md). Strict numeric scales/ranges preserve structure; `--profile expand` enables exact integral alternatives subject to RP-03. Scaled/ranged composite quantities are deferred. Legacy remains the reproducible baseline.

## Composite scale/range and performance (NEMO-05I-03B)

See [NEMO-05I-03B](../../../docs/archive/grammars/NEMO-05I-03B.md). Strict profiles support selected scaled/ranged quantities. Optional profile FAR caching: `--cache-dir .cache/uk`. Run `python scripts/benchmark_wfst.py --profile strict` in a fresh process to separate graph preparation from warm inference. Runtime validation pending.

## Consistent graph preparation (PERF-05)

See [PERF-05](../../../docs/archive/optimization/PERF-05.md). Candidate verbalizers are prepared identically in memory and for FAR export. Precompile a deployment profile with `python scripts/compile_grammars.py --profile strict --cache-dir .cache/uk-production`. Use the same cache directory at runtime. Benchmark preparation and warm latency separately; local verification pending.

## Monetary components (NEMO-05I-04A)

See [NEMO-05I-04A](../../../docs/archive/grammars/NEMO-05I-04A.md). Nonlegacy profiles support formal fractional amounts, selected qualified currency names, UAH minor-only amounts and explicit canonical hryvnia/kopeck pairs. Legacy unchanged. Local regression verification pending.

## Explicit DURATION and regression caching (NEMO-05I-04B / PERF-06)

See [NEMO-05I-04B](../../../docs/archive/grammars/NEMO-05I-04B.md). Nonlegacy profiles add eight-unit explicit durations and preserve written precision. Use `python scripts/run_tests.py --cache-dir .cache/regression` for repeatable cached regression runs; unchanged grammar fingerprints reuse FARs. Preparation events: outputs/grammar-preparation.jsonl. Runtime validation pending.

## MEASURE and parallel FAR preparation (NEMO-05I-04C / PERF-07)

See [NEMO-05I-04C](../../../docs/archive/grammars/NEMO-05I-04C.md). Optional independent compilation jobs: `python scripts/compile_profiles.py --jobs 2 --cache-dir .cache/regression`. Then run `python scripts/run_tests.py --cache-dir .cache/regression`. Local validation and speedup measurements pending; each worker may require several GB RAM.

## Calendar formats (NEMO-05I-05A)

See [NEMO-05I-05A](../../../docs/archive/grammars/NEMO-05I-05A.md). Nonlegacy DATE extends Ukrainian calendar formats; explicit `scripts/date_format.py` takes a separate `--format-locale` for known DMY/MDY slash and English month input. Existing ISO order is a known gap. Compile with two workers and run cached regression; runtime verification pending.

## Clock and positional duration (NEMO-05I-05B)

See [NEMO-05I-05B](../../../docs/archive/grammars/NEMO-05I-05B.md). Nonlegacy TIME supports H12/H24 and selected ranges; explicit HM/HMS/MS duration reading via `scripts/temporal_format.py --interpretation HM`. Use cached regressions after profile compilation. Contextual selection and natural variants remain deferred; local runtime verification pending.

## Calendar periods and ranges (NEMO-05I-05C1)

See [NEMO-05I-05C1](../../../docs/archive/grammars/NEMO-05I-05C1.md). Nonlegacy DATE adds marked calendar periods, validated academic years and compact shared/repeated date ranges. ISO output order and sentence locale integration remain for 05I-05C2. Runtime validation pending.

## Consolidated Core checkpoint (05I-05C2 / 06 / PERF-08)

See [consolidated specification](../../../docs/archive/grammars/NEMO-05I-CORE-CONSOLIDATED.md). Use `python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression` for full verification, or `--target tests/test_core_local.py --output-dir outputs/targeted` for isolated development. Optional DATE `--format-locale` and ISO routing preserve raw classifier input. Runtime validation pending.

## CORE-02 numeric extensions

See [CORE-02](../../../docs/archive/grammars/CORE-02.md). Standalone large CARDINAL, grouped/compound ORDINAL and explicit English numeric format routing. Use `scripts/number_format.py` for explicit class/locale and `scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression` for validation. Runtime verification pending.

## ARCH-01 class-routed prototype

See [ARCH-01](../../../docs/archive/architecture/ARCH-01.md). Existing sentence APIs remain the monolithic baseline. Experimental `scripts/class_routed.py` exposes aligned spans and lazy class candidate lattices; `archive/scripts/benchmark_arch.py` compares separate processes. Runtime validation pending.

## ARCH-02 automatic hypothesis analysis

See [ARCH-02](../../../docs/archive/architecture/ARCH-02.md). `scripts/analyze_sentence.py` exposes bounded classification paths, class-local candidates and explicit offset-preserving reconstruction. No automatic contextual selection. Existing backends unchanged; runtime verification pending.

## ARCH-03 contextual reference

See [ARCH-03](../../../docs/archive/architecture/ARCH-03.md). Opt-in `scripts/contextual_normalize.py` selects existing exact-span candidates using explicit label evidence, with abstention and trace. Runtime-only selector edits no longer invalidate grammar FARs after the initial fingerprint migration. Baselines unchanged; local verification pending.

## ARCH-04 closed-set fallback

See [ARCH-04](../../../docs/archive/architecture/ARCH-04.md). Candidate evidence and provider-neutral batch requests, no model/network calls. `scripts/evaluate_contextual.py` reports development-only metrics; grammar fingerprint unchanged. Protected logical-invalid cases deferred.
