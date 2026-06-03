#!/usr/bin/env bash
# Cannabis Mapper pipeline orchestrator.
#
# Data flow:
#   Phase 2 (skipped here): raw inputs from prepared ZIP (GeoTIFF cache, DCC CSV, TIGER, ordinance)
#   Phase 3: GeoTIFF cache -> county_seasonal_ndvi.parquet (+ CSV)
#   Phase 4: parquet + licenses -> cluster CSVs + figures
#
# Grading: bash scripts/run_all.sh --only-analysis
#   Requires data/raw/ and data/processed/sentinel_2/county_seasonal_ndvi.parquet already built.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

venv_py() {
  if [[ -f ".venv/Scripts/python.exe" ]]; then
    echo ".venv/Scripts/python.exe"
  elif [[ -f ".venv/Scripts/python" ]]; then
    echo ".venv/Scripts/python"
  elif [[ -f ".venv/bin/python" ]]; then
    echo ".venv/bin/python"
  else
    echo "error: no .venv - run: bash scripts/setup_local_env.sh" >&2
    exit 1
  fi
}

_java_works() {
  command -v java >/dev/null 2>&1 && java -version >/dev/null 2>&1
}

_normalize_windows_path() {
  local p="${1}"
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -u "${p}"
    return 0
  fi
  local drive
  p="${p//\\//}"
  if [[ "${p}" =~ ^([A-Za-z]):/(.*)$ ]]; then
    drive="$(printf '%s' "${BASH_REMATCH[1]}" | tr '[:upper:]' '[:lower:]')"
    p="/${drive}/${BASH_REMATCH[2]}"
  fi
  printf '%s' "${p}"
}

_find_temurin_java() {
  local roots=()
  if [[ -n "${LOCALAPPDATA:-}" ]]; then
    roots+=( "$(_normalize_windows_path "${LOCALAPPDATA}")/Programs/Eclipse Adoptium" )
  fi
  roots+=( "${HOME}/AppData/Local/Programs/Eclipse Adoptium" )
  roots+=( "/c/Program Files/Eclipse Adoptium" )

  local root match normalized
  shopt -s nullglob
  for root in "${roots[@]}"; do
    [[ -d "${root}" ]] || continue
    for match in "${root}"/jdk-17*/bin/java.exe "${root}"/jdk-17*/bin/java; do
      if [[ -x "${match}" ]]; then
        normalized="${match}"
        if command -v cygpath >/dev/null 2>&1; then
          normalized="$(cygpath -u "${match}")"
        fi
        printf '%s' "${normalized}"
        shopt -u nullglob
        return 0
      fi
    done
  done
  shopt -u nullglob
  return 1
}

ensure_java_for_pyspark() {
  if _java_works; then
    return 0
  fi

  if [[ -n "${JAVA_HOME:-}" ]]; then
    local fixed_home
    fixed_home="$(_normalize_windows_path "${JAVA_HOME}")"
    if [[ -d "${fixed_home}/bin" ]]; then
      export JAVA_HOME="${fixed_home}"
      export PATH="${JAVA_HOME}/bin:${PATH}"
      if _java_works; then
        echo "OK: configured JAVA_HOME=${JAVA_HOME}"
        java -version 1>&2
        return 0
      fi
    fi
    echo "warning: JAVA_HOME=${JAVA_HOME} but java is not working; searching for Temurin install" >&2
    unset JAVA_HOME
  fi

  local java_exe=""
  java_exe="$(_find_temurin_java || true)"
  if [[ -z "${java_exe}" ]]; then
    echo "error: Java not found. Install Java 17+ (Temurin) and ensure java -version works." >&2
    echo "  Quick fix (Git Bash, forward slashes only):" >&2
    echo '    export JAVA_HOME="$(ls -d "$HOME/AppData/Local/Programs/Eclipse Adoptium"/jdk-17* | head -1)"' >&2
    echo '    export PATH="$JAVA_HOME/bin:$PATH"' >&2
    echo "  See docs/software_requirements.md for details." >&2
    return 1
  fi

  export JAVA_HOME
  JAVA_HOME="$(cd "$(dirname "${java_exe}")/.." && pwd)"
  export PATH="${JAVA_HOME}/bin:${PATH}"
  echo "OK: configured JAVA_HOME=${JAVA_HOME}"
  java -version 1>&2
}

run_phase_4_analysis() {
  local py="$1"
  echo "Phase 4: analysis (reads parquet + license CSV; does not read GeoTIFFs)"
  "$py" scripts/analysis/join_cultivation_licenses_to_ndvi.py
  "$py" scripts/analysis/plot_precluster_eda.py
  ensure_java_for_pyspark
  "$py" scripts/analysis/cluster_license_density_analysis.py
  "$py" scripts/analysis/plot_cluster_eda_diagnostics.py
  "$py" scripts/analysis/plot_cluster_license_choropleth.py
  "$py" scripts/analysis/plot_ndvi_delta_quilt.py
  "$py" scripts/analysis/plot_ndvi_time_series.py
}

if [[ "${1:-}" == "--only-analysis" ]]; then
  echo "Phase 1: setup - skipped (--only-analysis)"
  echo "Phase 2: data acquisition / filtering - skipped (use prepared raw-data ZIP)"
  echo "Phase 3: NDVI features - skipped (use existing county_seasonal_ndvi.parquet)"
  run_phase_4_analysis "$(venv_py)"
  exit 0
fi

echo "Phase 1: setup"
bash scripts/setup_local_env.sh

echo "Phase 2: data acquisition / filtering - skipped"
echo "  Raw inputs expected under data/raw/ (DCC CSV, TIGER, CDSE NDVI GeoTIFF cache)."
echo "  Using prepared data bundle in data/raw/."

py="$(venv_py)"

echo "Phase 3: NDVI features (GeoTIFF cache -> parquet)"
"$py" scripts/dataset/build_county_seasonal_ndvi.py --config config/pipeline_defaults.json

run_phase_4_analysis "$py"
