# Pipeline Overview

How the Cannabis Mapper pipeline runs from raw data to final outputs.

**Entry point:** `bash scripts/run_all.sh`  
Config: `config/pipeline_defaults.json` - **45 counties**, seasons spring/summer/fall, years **2020-2025**.

---

## `run_all.sh` flags

| Command | What runs |
|---------|-----------|
| `bash scripts/run_all.sh` | Phase 1 setup -> Phase 3 NDVI build -> Phase 4 analysis |
| `bash scripts/run_all.sh --only-analysis` | Phase 4 only (requires `.venv` and `data/raw/`) |

No other flags are implemented. To rebuild NDVI without re-running setup, run Phase 3 and Phase 4 separately (see below).

---

## Phase 1 - Environment setup

| | |
|---|---|
| Script | `scripts/setup_local_env.sh` |
| Output | `.venv` with packages from `requirements.txt` |

---

## Phase 2 - Data acquisition (skipped in `run_all.sh`)

| | |
|---|---|
| Step | Prepared raw data |
| Input | `data/raw/` from the submission ZIP |
| Note | The grading path uses the prepared data bundle and `bash scripts/run_all.sh`. |

---

## Phase 3 - NDVI feature engineering

| | |
|---|---|
| Script | `scripts/dataset/build_county_seasonal_ndvi.py --config config/pipeline_defaults.json` |
| Input | Cached GeoTIFFs in `data/raw/sentinel_2/cdse_ndvi/` |
| Output | `data/processed/sentinel_2/county_seasonal_ndvi.parquet` (+ `.csv`) |

| Parameter | Value |
|-----------|-------|
| Counties | 45 (see `pipeline_defaults.json`) |
| Seasons | spring, summer, fall |
| Years | 2020-2025 |
| Resolution | 1000 m |
| Raster cache | `data/raw/sentinel_2/cdse_ndvi/` (~810 TIFs) |

---

## Phase 4 - Analysis (`--only-analysis`)

Runs in order inside `run_all.sh`:

| Step | Script | Output |
|------|--------|--------|
| 4a Join | `join_cultivation_licenses_to_ndvi.py` | `data/processed/ca_dcc_license/county_ndvi_license_features.csv` |
| 4b Pre-cluster EDA | `plot_precluster_eda.py` | `precluster_eda_panels.png`, `precluster_eda_license_vs_ndvi.png` |
| 4c Cluster | `cluster_license_density_analysis.py` | `cluster_license_density_k{2,3,4}.csv` |
| 4d Cluster EDA | `plot_cluster_eda_diagnostics.py` | `cluster_eda_diagnostics.png` |
| 4e Choropleth | `plot_cluster_license_choropleth.py` | `cluster_license_choropleth_k{3,4}.png` |
| 4f NDVI quilt | `plot_ndvi_delta_quilt.py` | `ndvi_delta_quilt.png` |
| 4g Time series | `plot_ndvi_time_series.py` | `ndvi_time_series.png` |

**Requires Java 17+** for step 4c (PySpark MLlib K-means). Join and plots do not need Java.

Phase 4 reads **`county_seasonal_ndvi.parquet`** (not GeoTIFFs). GeoTIFFs are only used in Phase 3.

Clustering uses **NDVI-only** features (spring/summer/fall means averaged across configured years). License counts and ordinance status are applied after clustering for Bucket A/B prioritization.

---

## Run commands

```bash
# First run (build parquet + analysis)
bash scripts/setup_local_env.sh
bash scripts/run_all.sh

# Re-run analysis only (after parquet exists)
bash scripts/run_all.sh --only-analysis
```

---

## Data flow

```
data/raw/ -> county_seasonal_ndvi.parquet -> county_ndvi_license_features.csv
county_ndvi_license_features.csv -> cluster_license_density_k*.csv -> choropleth PNGs
county_ndvi_license_features.csv -> EDA + diagnostics + quilt + time series PNGs
```

---

## Related docs

[how_to_load_raw_data.md](./how_to_load_raw_data.md) · [software_requirements.md](./software_requirements.md) · [cdse_sentinel2_setup.md](./cdse_sentinel2_setup.md)
