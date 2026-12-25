#!/usr/bin/env bash
# Source this file from the repository root:
#   source Research/Experiments/env.sh
#
# All research repositories and cached weights live inside this workspace.
# Override TTS_PY / NEMO_PY / NEMO_CACHE if you reuse prepared external checkouts.

export PATH="/opt/homebrew/bin:$PATH"

if [ -n "${BASH_SOURCE[0]:-}" ]; then
  _ENV_SCRIPT="${BASH_SOURCE[0]}"
elif [ -n "${ZSH_VERSION:-}" ]; then
  eval '_ENV_SCRIPT="${(%):-%x}"'
else
  _ENV_SCRIPT="$0"
fi
REPO_ROOT="$(cd "$(dirname "$_ENV_SCRIPT")/../.." && pwd)"
unset _ENV_SCRIPT
export DISSERTATION_ROOT="$REPO_ROOT"
export TTS_FRONTEND_METHODS_ROOT="$REPO_ROOT/Research/Methods"
export TTS_FRONTEND_MODEL_CACHE="$REPO_ROOT/Code/tts_frontend/.models"
export TTS_FRONTEND_STANZA_MODEL_DIR="$REPO_ROOT/Code/tts_frontend/.models/stanza"
export TTS_FRONTEND_FASTTEXT_MODEL="$REPO_ROOT/Code/tts_frontend/.models/lid.176.ftz"
export TTS_FRONTEND_LILSTRESSOR_MODEL="$REPO_ROOT/Code/tts_frontend/.models/lilstressor-uk"
export TTS_FRONTEND_LILSTRESSOR_REPO="$REPO_ROOT/Research/Methods/External/lilstressor-uk"
export TTS_FRONTEND_PHONEMIZER_REPO="$REPO_ROOT/Research/Methods/External/phonemizer"
export TTS_FRONTEND_NEMO_SEMANTIC_HEAD="$REPO_ROOT/Research/Methods/Own/nemo-uk/models/semantic-head-v2.json"
export TTS_FRONTEND_STRESS_REPO="$REPO_ROOT/Research/Methods/External/ukrainian-word-stress"
export TTS_FRONTEND_G2P_REPO="$REPO_ROOT/Research/Methods/External/ukrainian-tts-preprocessing"

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1

# Optional external or in-repo virtual environments and FAR cache.
export TTS_PY="${TTS_PY:-$REPO_ROOT/Code/tts_frontend/.venv/bin/python}"
export NEMO_PY="${NEMO_PY:-$REPO_ROOT/Research/Methods/Own/nemo-uk/.venv/bin/python}"
export TTS_FRONTEND_NEMO_PYTHON="${TTS_FRONTEND_NEMO_PYTHON:-$NEMO_PY}"
export NEMO_CACHE="${NEMO_CACHE:-$REPO_ROOT/Research/Methods/Own/nemo-uk/.cache/regression}"
export TTS_FRONTEND_NEMO_CACHE_DIR="${TTS_FRONTEND_NEMO_CACHE_DIR:-$NEMO_CACHE}"
