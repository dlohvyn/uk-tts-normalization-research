# Install Ukrainian NeMo from source

[Project overview](../README.md) · [Evaluation](evaluation.md)

## Fresh checkout

Use Git, uv, a Python 3.11 environment and a filesystem that supports directory symlinks. On macOS, read the [native build notes](#macos-native-build) first. Run from the repository root.

```sh
./setup.sh
source .venv/bin/activate
```

[setup.sh](../setup.sh) clones NVIDIA NeMo Text Processing if absent, checks out the [recorded revision](../.research-env/upstream-sha.txt) and creates `.venv` if needed. It installs the [pinned base packages](../.research-env/requirements-resolved.txt), NeMo and the [runtime](../runtime/pyproject.toml) in the project environment. Both local projects use editable installs. The script checks dependency compatibility, import locations and the CLI. The first installation needs access to GitHub and the package registry.

Run the same command again to repair an interrupted package install or refresh dependencies. Existing checkouts must be at the pinned revision. The script leaves other revisions untouched. Preserve local changes before switching revisions. The reference environment uses Python 3.11.14, Pynini 2.1.7 and NeMo Text Processing 1.1.0.

## Existing installations

If an older setup copied the grammar into NeMo, run this once.

```sh
./setup.sh --migrate-copy
```

The [installer](../install_extension.py) registers Ukrainian in NeMo and creates the following relative directory link.

```text
NeMo-text-processing/nemo_text_processing/text_normalization/uk -> ../../../uk
```

Migration requires matching paths and file contents, ignoring generated Python bytecode caches. A different directory or an unrelated link stops installation. Inspect differences with `diff -qr -x __pycache__ uk NeMo-text-processing/nemo_text_processing/text_normalization/uk`. Preserve independent changes and reconcile them before retrying.

Edit only the repository [uk/](../uk/) source. Both paths now access the same files, including lexical tables. Restart long-running Python processes after edits. No copying or synchronization is needed. Recreate the virtual environment if you relocate the project because editable package metadata may contain absolute paths.

## Verify an existing installation

```sh
.venv/bin/python install_extension.py
.venv/bin/python -m pytest -q tests/test_installer.py
.venv/bin/uk-tn --help
```

The installer alone works offline against the pinned checkout. Repeating it leaves a correct link and registration unchanged. The tests verify that the imported grammar resolves to this repository and exercise migration and rollback in temporary directories.

## macOS native build

The tested Apple Silicon setup uses a C++ compiler and Homebrew OpenFst 1.8.4. Install the Xcode command line tools and OpenFst before building Pynini from source. The setup script detects Homebrew OpenFst. For a separate OpenFst installation with GRM support, set its prefix explicitly.

```sh
OPENFST_PREFIX="$HOME/.local/openfst-1.8.3" ./setup.sh
```

## Full regression suite

The base install supports native inference and installer checks. The full suite includes neural model tests using small random models. Install the additional libraries first.

```sh
./setup.sh --hybrid
.venv/bin/python scripts/run_tests.py --compile-jobs 4 --cache-dir .cache/regression --output-dir outputs/regression
.venv/bin/python -m pytest -q archive/tests --junitxml=outputs/archive-tests.xml
```

Reduce `--compile-jobs` on machines with limited memory. The archived experiments have a [separate guide](../archive/README.md).

## Optional hybrid inference

From a fresh checkout or an existing base install, run the following from the repository root. Use the prerequisites above. The reference platform is Python 3.11 on Apple Silicon. Other platforms need compatible PyTorch and Pynini builds.

```sh
./setup.sh --hybrid
source .venv/bin/activate
```

For an old copied grammar, combine `--hybrid --migrate-copy`. Plain `./setup.sh` still installs the base environment. The hybrid command installs both runtime extras, [pinned packages](../.research-env/requirements-hybrid.txt) and [dependency constraints](../.research-env/constraints-hybrid.txt). The first setup requires network access to the package registry, GitHub and Hugging Face. Allow several GB for packages, build files and model caches.

| Resource | Installation and reuse |
|---|---|
| Ukrainian XLM-R encoder and masked language model | One shared `ukr-models/xlm-roberta-base-uk` checkpoint at revision `e68ebff4c43f1a9db1027f728508a984b34dd224`. The installer fetches about 420 MiB of weights plus the tokenizer and configuration into the Hugging Face cache. |
| Ukrainian morphology | The `uk_core_news_sm` 3.8.0 wheel and Ukrainian dictionaries install in the project virtual environment. |
| Semantic classifier | The [reference head](../models/semantic-head-v2.json) contains numeric parameters trained on 102 examples. Setup restores it to `.cache/semantic-head-v2.json` without training. Keep the reference JSON and [checksums](../models/hybrid.json) with the repository. |

The installer verifies the five checkpoint files and semantic head against SHA-256 checksums. It then runs classification, masked scoring and parsing on CPU with downloads disabled. Repeating the command reuses valid cached files. No GPU or separate training run is required.

### Offline verification and inference

```sh
.venv/bin/python scripts/setup_hybrid.py --check
HF_HUB_OFFLINE=1 .venv/bin/uk-tn --device cpu --mode hybrid_spacy_pll \
  --semantic-head .cache/semantic-head-v2.json --optimization-profile h2e \
  --cache-dir .cache/regression 'Я маю 2 книжки.'
```

Use `--mode hybrid_pll` for scoring without spaCy. The first sentence may take minutes while grammars compile. The provider check does not compile sentence grammars. Optional linguistic passes remain configurable separately.

### Moving machines and troubleshooting

- Transfer the Git project including `.research-env/`, `models/`, `setup.sh` and `scripts/setup_hybrid.py`. Recreate the environment with `./setup.sh --hybrid`. Keep any custom heads separately.
- To choose a model cache, export `HF_HOME=/absolute/path/to/cache` before installation and keep the same setting for inference. For offline model reuse, transfer the entire Hugging Face `hub/models--ukr-models--xlm-roberta-base-uk` directory including blobs and snapshot symlinks. Installing packages on a fresh machine still requires network access or a prepared package cache.
- If a download is interrupted, rerun the hybrid setup online with `HF_HUB_OFFLINE` unset. If Xet transfers fail, retry with `HF_HUB_DISABLE_XET=1 ./setup.sh --hybrid`.
- If checksums differ, preserve the local files before taking action. Move a custom cached head to a separate filename and rerun setup. For a damaged checkpoint, use a fresh `HF_HOME`. Setup never overwrites a different head.
- To regenerate a classifier for research, run `.venv/bin/python scripts/export_semantic_head.py --device cpu --output outputs/experimental-head.json` after setup. A retrained head can differ numerically from the reference. Select it explicitly with `--semantic-head`.
