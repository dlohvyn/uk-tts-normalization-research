#!/bin/sh
# Prepare or verify an editable checkout. No activation required.
set -eu
cd "$(dirname "$0")"
hybrid=false
migrate=false
for option in "$@"; do
    case "$option" in
        --hybrid) hybrid=true ;;
        --migrate-copy) migrate=true ;;
        *) echo "Usage: ./setup.sh [--hybrid] [--migrate-copy]" >&2; exit 2 ;;
    esac
done
# A Pynini source build needs the OpenFst headers and libraries.
if [ -z "${OPENFST_PREFIX:-}" ] && command -v brew >/dev/null 2>&1; then
    OPENFST_PREFIX=$(brew --prefix openfst 2>/dev/null || true)
fi
if [ -n "${OPENFST_PREFIX:-}" ] && [ -d "$OPENFST_PREFIX/include/fst" ]; then
    export CPPFLAGS="-I$OPENFST_PREFIX/include ${CPPFLAGS:-}"
    export CXXFLAGS="-I$OPENFST_PREFIX/include ${CXXFLAGS:-}"
    export LDFLAGS="-L$OPENFST_PREFIX/lib -Wl,-rpath,$OPENFST_PREFIX/lib ${LDFLAGS:-}"
fi
checkout=NeMo-text-processing
pin=$(cat .research-env/upstream-sha.txt)
if [ ! -e "$checkout" ]; then
    git clone --no-checkout https://github.com/NVIDIA/NeMo-text-processing.git "$checkout"
    git -C "$checkout" checkout --detach "$pin"
fi
if [ ! -d .venv ]; then
    uv venv --python 3.11 .venv
fi
python=.venv/bin/python
set -- "$checkout"
if "$migrate"; then set -- "$@" --migrate-copy; fi
"$python" install_extension.py "$@"
set -- -e ./runtime
if "$hybrid"; then
    set -- -e './runtime[hybrid,morphology]' -r .research-env/requirements-hybrid.txt -c .research-env/constraints-hybrid.txt
fi
uv pip install --python "$python" -r .research-env/requirements-resolved.txt -e "./$checkout" "$@"
uv pip check --python "$python"
"$python" - <<'PYTHON'
from pathlib import Path
from nemo_text_processing.text_normalization.uk import graph_utils
import uk_tn_runtime

if not graph_utils.ROOT.samefile("uk"):
    raise SystemExit(f"Unexpected NeMo Ukrainian source: {graph_utils.ROOT}")
if not Path(uk_tn_runtime.__file__).parent.samefile("runtime/src/uk_tn_runtime"):
    raise SystemExit(f"Unexpected runtime: {uk_tn_runtime.__file__}")
print(f"Verified editable Ukrainian source: {graph_utils.ROOT}")
PYTHON
.venv/bin/uk-tn --help >/dev/null
if "$hybrid"; then
    "$python" scripts/setup_hybrid.py
    HF_HUB_OFFLINE=1 "$python" scripts/setup_hybrid.py --check
fi
