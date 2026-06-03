#!/usr/bin/env bash
# Create .venv and install requirements.txt. Run from repo root.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY_MODE=""
PY_CMD=""

python_runs() {
  local cmd="$1"
  case "${cmd}" in
    py)
      py -3 -c "import sys" >/dev/null 2>&1
      ;;
    *)
      if command -v "${cmd}" >/dev/null 2>&1; then
        local resolved
        resolved="$(command -v "${cmd}")"
        if [[ "${resolved}" == *WindowsApps* ]]; then
          return 1
        fi
        "${cmd}" -c "import sys" >/dev/null 2>&1
      else
        return 1
      fi
      ;;
  esac
}

resolve_python() {
  if [[ -n "${PYTHON:-}" ]]; then
    if python_runs "${PYTHON}"; then
      PY_MODE="cmd"
      PY_CMD="${PYTHON}"
      return 0
    fi
    echo "error: PYTHON=${PYTHON} is set but does not run." >&2
    exit 1
  fi
  if python_runs py; then
    PY_MODE="py"
    return 0
  fi
  if python_runs python; then
    PY_MODE="cmd"
    PY_CMD="python"
    return 0
  fi
  if python_runs python3; then
    PY_MODE="cmd"
    PY_CMD="python3"
    return 0
  fi
  echo "error: no working Python (tried py -3, python, python3)." >&2
  exit 1
}

run_python() {
  if [[ "${PY_MODE}" == "py" ]]; then
    py -3 "$@"
  else
    "${PY_CMD}" "$@"
  fi
}

resolve_python

if [[ ! -d ".venv" ]]; then
  echo "Creating .venv at ${ROOT}/.venv"
  run_python -m venv .venv
else
  echo "Using existing .venv"
fi

if [[ -f ".venv/Scripts/python.exe" ]]; then
  VENV_PY=".venv/Scripts/python.exe"
elif [[ -f ".venv/Scripts/python" ]]; then
  VENV_PY=".venv/Scripts/python"
elif [[ -f ".venv/bin/python" ]]; then
  VENV_PY=".venv/bin/python"
else
  echo "error: .venv has no python executable." >&2
  exit 1
fi

"${VENV_PY}" -m pip install --upgrade pip
"${VENV_PY}" -m pip install -r requirements.txt

if [[ ! -f ".env" && -f ".env.example" ]]; then
  echo "Note: copy .env.example to .env if rebuilding NDVI from CDSE."
fi

if command -v java >/dev/null 2>&1; then
  echo "OK: Java detected ($(java -version 2>&1 | head -n 1))"
else
  echo "Note: Java 17+ is required for PySpark clustering." >&2
  echo "  run_all.sh auto-detects Temurin 17, or set manually:" >&2
  echo '    export JAVA_HOME="$(ls -d "$HOME/AppData/Local/Programs/Eclipse Adoptium"/jdk-17* | head -1)"' >&2
  echo '    export PATH="$JAVA_HOME/bin:$PATH"' >&2
  echo "  See: docs/software_requirements.md" >&2
fi

echo "Done. Next: bash scripts/run_all.sh"
